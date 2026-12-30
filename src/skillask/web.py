"""The app and its small JSON API, for the person at this computer only. The window (desktop.py) and `skillask serve` show it.

What a page may send is a request, answers and a round number. The model, its address, the key, files and skills are
set by whoever starts the server. In the app, its person may also give a key for one of seven known services and pick a
model there. The page can't name an address, and it never gets a key back. Only the app keeps earlier jobs, in one file on this computer that its window can empty.
"""

from __future__ import annotations

import copy
import json
import secrets
import select
import signal
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import metadata
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from . import brain, brain_cli, github_skills, in_page, library, mind, own_key, providers
from .engine import Engine

PORT = 8765
APP = Path(__file__).resolve().parent / "app"  # the pages of the app
MAX_BODY = 64 * 1024
MAX_REQUEST, MAX_ANSWER, MAX_ANSWERS = 8000, 1000, brain.MAX_ROUNDS * brain.PER_ROUND
READ_TIMEOUT = 10  # seconds to send a request
THINKING, CONNECTIONS = 2, 32  # at the same time
MAX_TALKS, MAX_KEPT, SECONDS = 20, 200, 240  # finished jobs in the file, conversations kept in memory, and the time for one answer of the model
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                               "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}


RUN = ("small", "without_a_model", "look", "words", "shelves", "message", "search", "skill")


class WebError(Exception):
    """An answer other than 200. The message is shown to the caller."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def site_files(folder: Path) -> dict[str, Path]:
    """Every address that serves a file. Anything not in this list doesn't exist, so no path can lead out of the site."""
    found = {}
    for pattern in ("index.html", "app.js", "style.css", "logo.svg", "fonts/*.woff2", "licenses/*.txt"):
        for path in folder.glob(pattern):
            if path.is_file() and not path.is_symlink():
                found["/" + path.relative_to(folder).as_posix()] = path
    if "/index.html" in found:
        found["/"] = found["/index.html"]
    return found


def _fields(body: Any, known: set[str]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise WebError(400, "send a JSON object")
    if set(body) - known:
        raise WebError(400, f"only these fields are allowed: {', '.join(sorted(known))}")
    return body


def _words(value: Any, name: str, most: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise WebError(400, f"{name} must be text")
    if len(value) > most:
        raise WebError(413, f"{name} is longer than {most} characters")
    return value.encode("utf-8", "replace").decode("utf-8")


def think_state(body: Any) -> dict[str, Any]:
    """The state for the brain, built from what a page may send. Everything else is set here."""
    body = _fields(body, {"request", "answers", "round"})
    answers, done = body.get("answers", []), body.get("round", 0)
    if type(done) is not int or not 0 <= done <= brain.MAX_ROUNDS:
        raise WebError(400, f"round must be a number from 0 to {brain.MAX_ROUNDS}")
    if not isinstance(answers, list) or len(answers) > MAX_ANSWERS:
        raise WebError(400, f"answers must be a list of at most {MAX_ANSWERS}")
    said = [_fields(a, {"question", "answer"}) for a in answers]
    return {
        "request": _words(body.get("request"), "request", MAX_REQUEST), "round": done, "skills": brain_cli.catalogue(), "rules": True,
        "answers": [{"question": _words(a.get("question"), "question", MAX_ANSWER), "answer": _words(a.get("answer"), "answer", MAX_ANSWER)}
                    for a in said],
    }


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # on Windows it would let another program share the port
    request_queue_size = 32

    def __init__(self, port: int = PORT, provider: str = "", model: str = "", site: Path | None = None, engine: Engine | None = None, keep: Path | None = None, brains: own_key.Brains | None = None):
        self.engine, self.keep = engine, keep  # Qwen inside the app, and the file with earlier jobs
        self.brains = brains  # only in the app: Qwen, or a service with the person's own key
        self.wanted = (provider, model)
        self.files = site_files(site or APP)
        self.thinking = threading.BoundedSemaphore(THINKING)
        self.connections = threading.BoundedSemaphore(CONNECTIONS)
        self.closing = threading.Event()
        self.talks: dict[str, Any] = {}
        self.talks_lock = threading.Lock()
        self.scratch = tempfile.TemporaryDirectory(prefix="skillask-web-", ignore_cleanup_errors=True)
        try:
            super().__init__(("127.0.0.1", port), Handler)
        except BaseException:
            self.scratch.cleanup()
            raise
        self.names = {f"{name}:{self.server_port}" for name in ("127.0.0.1", "localhost")}
        if self.server_port == 80:
            self.names |= {"127.0.0.1", "localhost"}

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self.connections.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.connections.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connections.release()

    def handle_error(self, request: Any, client_address: Any) -> None:
        kind = sys.exc_info()[0]
        if kind and not issubclass(kind, OSError):  # a caller that hangs up is normal
            print(f"skillask: a request failed ({kind.__name__})", file=sys.stderr)

    def server_close(self) -> None:
        self.closing.set()
        super().server_close()
        self.scratch.cleanup()

    # -- what the API does

    def talk(self, body: Any, stopped: Any) -> dict[str, Any]:
        """One step of mind.py. The state stays here: a page sends a request, or the id of a conversation and an answer."""
        body = _fields(body, {"request", "id", "answer", "do"})
        if "id" in body:
            key = str(body["id"])
            with self.talks_lock:
                state = copy.deepcopy(self.talks.get(key)) or self.kept().get(key, {}).get("state")
            if state is None:
                raise WebError(404, "That conversation is gone. Start over.")
        else:
            key, state = secrets.token_hex(8), None
            request = _words(body.get("request"), "request", MAX_REQUEST)
        if not self.thinking.acquire(blocking=False):
            raise WebError(429, "The model is still busy with earlier requests. Try again in a moment.")
        try:
            provider = (self.brains.provider() if self.brains else None) if self.engine else self.choose()
            if state is None:
                state = mind.begin(request)
            elif body.get("do") == "enough" and state["ask"]:
                state = mind.enough(state)
            elif body.get("do") == "construct" and state["phase"] == "done" and state["understood"]:
                state = mind.construct(state)
            elif state["ask"] and "answer" in body:
                state = mind.answered(state, _words(body["answer"], "answer", MAX_ANSWER))
            else:
                raise WebError(400, "that conversation doesn't wait for this")
            state = mind.think(state, (lambda call: self.engine.ask(call, stopped)) if provider is None else (lambda call: providers.ask(provider, call["messages"], call["schema"], seconds=SECONDS, stopped=stopped)))
            state["by"] = provider.model if provider else "Qwen"
        except providers.BrainError as error:
            raise WebError(503, str(error)) from None
        finally:
            self.thinking.release()
        with self.talks_lock:
            self.talks[key] = state
            while len(self.talks) > MAX_TALKS:
                self.talks.pop(next(iter(self.talks)))
            if state["phase"] == "done" and self.keep:
                jobs = self.kept()
                jobs[key] = {"when": jobs.get(key, {}).get("when") or int(time.time()), "state": state | {"call": None}}
                self.write(dict(sorted(jobs.items(), key=lambda j: j[1]["when"])[-MAX_KEPT:]))
        return {"id": key, "state": {k: v for k, v in state.items() if k != "call"}}

    # -- earlier jobs. Callers hold talks_lock

    def kept(self) -> dict[str, Any]:
        try:
            got = json.loads(self.keep.read_text(encoding="utf-8")) if self.keep else {}
        except (OSError, ValueError):
            return {}
        return {k: j for k, j in got.items() if isinstance(j, dict) and isinstance(j.get("state"), dict) and isinstance(j.get("when"), int)} if isinstance(got, dict) else {}

    def write(self, jobs: dict[str, Any]) -> None:
        try:
            self.keep.parent.mkdir(parents=True, exist_ok=True)
            new = self.keep.with_suffix(".new")
            new.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
            new.replace(self.keep)
        except OSError as error:
            print(f"skillask: the job could not be kept ({type(error).__name__})", file=sys.stderr)

    def jobs(self, body: Any) -> dict[str, Any]:
        """The list, one job to open again ("open"), or fewer jobs ("forget": an id, or "all")."""
        body = _fields(body, {"open", "forget"})
        with self.talks_lock:
            jobs = self.kept()
            if "open" in body:
                if str(body["open"]) not in jobs:
                    raise WebError(404, "That job is gone.")
                return {"id": str(body["open"]), "state": jobs[str(body["open"])]["state"]}
            if "forget" in body:
                gone = set(jobs) if body["forget"] == "all" else {str(body["forget"])}
                jobs = {k: j for k, j in jobs.items() if k not in gone}
                for key in gone:
                    self.talks.pop(key, None)
                if self.keep:
                    self.write(jobs)
        return {"jobs": [{"id": k, "when": j["when"], "request": str(j["state"].get("request", ""))[:200], "skill": (j["state"].get("skill") or {}).get("name") or (j["state"].get("skill") or {}).get("id") or ""}
                         for k, j in reversed(jobs.items())]}

    def qwen(self, body: Any) -> dict[str, Any]:
        """How Qwen is doing, and the two buttons for its download."""
        do = _fields(body, {"do"}).get("do")
        if not self.engine:
            return {"step": "outside", **self.models()}
        if do == "load":
            self.engine.get_model()
        elif do == "pause":
            self.engine.stop_loading.set()
        elif do == "wake" and self.engine.step in ("resting", "failed"):
            self.engine.wake()
        if self.brains and (at := self.brains.provider()):
            return {"step": "service", "name": at.model, "label": at.label}
        return self.engine.state()

    def brain(self, body: Any) -> dict[str, Any]:
        """Which brain the app uses. `models` checks a new key or uses the kept one, `use` picks a model, `forget` drops a key.
        `signin` opens OpenRouter's page in the browser, `stop` ends the waiting for it."""
        if not self.brains or not self.engine:
            raise WebError(404, "not found")
        body = _fields(body, {"do", "service", "key", "model"})
        do, kind, found = body.get("do"), str(body.get("service")), None
        if do is not None and kind not in own_key.SERVICES and not (do == "use" and kind == own_key.QWEN):
            raise WebError(400, "there is no such service")
        try:
            if do == "models":
                found = self.brains.list_models(kind, body.get("key") or "")
            elif do == "use":
                model = "" if kind == own_key.QWEN else _words(body.get("model"), "model", 200).strip()
                self.brains.choose(kind, model)
            elif do == "forget":
                self.brains.forget(kind)
            elif do == "signin" and kind == "openrouter":
                self.brains.sign_in(f"http://127.0.0.1:{self.server_port}/signin")
            elif do == "stop":
                self.brains.stop_signing()
            elif do is not None:
                raise WebError(400, "there is no such step")
        except ValueError as error:
            raise WebError(400, str(error)) from None
        except providers.BrainError as error:
            raise WebError(502, f"{own_key.SERVICES[kind][0]}: {error}") from None
        if do in ("use", "forget") and self.engine.wanted != (self.brains.use == own_key.QWEN):
            self.engine.want(self.brains.use == own_key.QWEN)
        return self.brains.state() | {"qwen": self.engine.state()} | ({"models": found} if found is not None else {})

    def run(self, body: Any) -> dict[str, Any]:
        """The steps that need no model. The same names as in finder.js, which runs them in the browser."""
        body = _fields(body, {"name", "given"})
        name, given = body.get("name"), body.get("given")
        if name not in RUN or not isinstance(given, list):
            raise WebError(400, "there is no such step")
        try:
            if name == "search":
                got = {"found": in_page.keep(github_skills.find(str(given[0])))}
            elif name == "skill":
                card = library.find(str(given[0]))
                page = github_skills.fetch([card["raw"]])[card["raw"]] if card and card["raw"] else {"status": 0}
                got = in_page.read_skill(card["id"], page["text"]) if card and page["status"] == 200 else {"problem": "GitHub could not be reached"}
            else:
                got = getattr(in_page, name)(*given)
        except github_skills.SearchError as error:
            got = {"problem": str(error)}
        except (TypeError, KeyError, IndexError, AttributeError, ValueError):
            raise WebError(400, "that step can't use what was sent") from None
        return {"got": got}

    def choose(self) -> providers.Provider:
        return providers.choose(*self.wanted)

    def models(self) -> dict[str, Any]:
        """What was found here and what would be used. Addresses and keys are left out."""
        found = [{"label": f.label, "models": list(f.models)} for f in providers.find()]
        try:
            return {"ready": True, "chosen": self.choose().public(), "message": "", "found": found}
        except providers.BrainError as error:
            return {"ready": False, "chosen": None, "message": str(error), "found": found}

    def think(self, body: Any, stopped: Any) -> dict[str, Any]:
        state = think_state(body)
        if not self.thinking.acquire(blocking=False):
            raise WebError(429, "The model is still busy with earlier requests. Try again in a moment.")
        try:
            try:
                step = brain.think(state, self.choose(), stopped)
            except providers.NotReady as error:
                step = {"step": "not_asked", "reason": str(error), "questions": [], "brief": None, "round": state["round"], "model": None}
        finally:
            self.thinking.release()
        brief = step["brief"] or {}
        return {k: step.get(k) for k in ("step", "reason", "round", "questions", "model")} | {
            "seconds": (step.get("call") or {}).get("seconds"),
            "assumptions": brief.get("assumptions", []), "skill": brief.get("skill", "none"), "skill_reason": brief.get("skill_reason", ""),
            "message": brain.for_claude(state["request"], state["answers"])}

    def route(self, body: Any) -> dict[str, Any]:
        """The offline router. Remote stages stay off whatever .env says, and its log goes to a folder that is deleted."""
        from router import RouterConfig, route

        prompt = _words(_fields(body, {"prompt"}).get("prompt"), "prompt", MAX_REQUEST)
        scratch = Path(self.scratch.name)
        empty = scratch / "empty"
        empty.mkdir(exist_ok=True)
        config = RouterConfig.from_env()
        config.embeddings, config.reranker, config.keys, config.log_prompts, config.log_dir = "off", "off", {}, False, scratch
        got = route(prompt, empty, config=config)
        return {"skill": got.selected_skills[0] if got.selected_skills else "none", "confidence": got.confidence, "reason": got.reason,
                "candidates": got.candidates, "milliseconds": got.latency_ms}


class Handler(BaseHTTPRequestHandler):
    server: Server
    server_version, sys_version = "SkillAsk", ""
    timeout = READ_TIMEOUT

    def log_message(self, *_: Any) -> None:
        """Nothing is logged."""

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self.reply({"error": message or "bad request"}, code)

    def reply(self, value: Any, code: int = 200, kind: str = "application/json; charset=utf-8") -> None:
        data = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf-8", "replace")
        self.close_connection = True
        self.send_response(code)
        for name, text in HEADERS.items():
            self.send_header(name, text)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)
        if code >= 400 and self.command != "HEAD":
            self.hear_out()

    def hear_out(self) -> None:
        """Reads what a refused caller is still sending. Closing at once could make its system throw our reply away."""
        end, left = time.monotonic() + 1, 4 * MAX_BODY
        try:
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(0.5)
            while left > 0 and time.monotonic() < end and (part := self.connection.recv(65536)):
                left -= len(part)
        except OSError:
            pass

    def guard(self) -> str:
        """The path, if the request comes from this server's own page or from a program on this computer.

        The Host check stops a website that points its own name at 127.0.0.1. The Origin check stops a page on
        another site, or on another port here, from using the API.
        """
        hosts, origins = self.headers.get_all("Host") or [], self.headers.get_all("Origin") or []
        if len(hosts) != 1 or hosts[0].lower() not in self.server.names:
            raise WebError(403, "this address is not allowed")
        if any(o.lower() != f"http://{hosts[0].lower()}" for o in origins):
            raise WebError(403, "requests from other sites are not allowed")
        path = urlsplit(self.path).path if self.path.startswith("/") else ""
        if path.startswith("/api/") and self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
            raise WebError(403, "requests from other sites are not allowed")
        return path

    def body(self) -> Any:
        if self.headers.get_content_type() != "application/json":
            raise WebError(415, "send application/json")
        sizes = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") or len(sizes) != 1 or not (sizes[0].isascii() and sizes[0].isdigit()):
            raise WebError(411, "send one Content-Length")
        if len(sizes[0]) > 9 or int(sizes[0]) > MAX_BODY:
            raise WebError(413, f"the request is larger than {MAX_BODY} bytes")
        left, parts, end = int(sizes[0]), [], time.monotonic() + READ_TIMEOUT
        while left:
            part = self.rfile.read1(left)
            if not part or time.monotonic() > end:
                raise WebError(408, "the request did not arrive in full")
            parts.append(part)
            left -= len(part)
        try:
            return json.loads(b"".join(parts))
        except (ValueError, RecursionError):
            raise WebError(400, "that is not JSON") from None

    def gone(self) -> bool:
        """True when the caller hung up or the server is stopping, so that the model can stop too."""
        if self.server.closing.is_set():
            return True
        try:
            readable = select.select([self.connection], [], [], 0)[0]
            return bool(readable) and self.connection.recv(1, socket.MSG_PEEK) == b""
        except (OSError, ValueError):
            return True

    def handle_safely(self, work: Any) -> None:
        try:
            work(self.guard())
        except WebError as error:
            self.reply({"error": str(error)}, error.code)
        except (FileNotFoundError, PermissionError) as error:  # one of our own files, so this isn't about the caller
            print(f"skillask: a file is missing ({error.filename})", file=sys.stderr)
            self.reply({"error": "a part of SkillAsk is missing. Install it again"}, 500)
        except OSError:
            self.close_connection = True  # the caller is gone, or too slow
        except Exception as error:  # noqa: BLE001 - the caller gets no details, the owner gets the type
            print(f"skillask: a request failed ({type(error).__name__})", file=sys.stderr)
            self.reply({"error": "something went wrong"}, 500)

    def get(self, path: str) -> None:
        if path == "/api/health":
            self.reply({"ok": True, "name": "skillask", "version": version()})
        elif path == "/api/models":
            self.reply(self.server.models())
        elif path in ("/api/think", "/api/route", "/api/talk", "/api/run", "/api/jobs", "/api/qwen", "/api/brain"):
            raise WebError(405, "use POST")
        elif path == "/signin" and self.server.brains and self.command == "GET":
            given = parse_qs(urlsplit(self.path).query)
            good = self.server.brains.signed_in(given.get("state", [""])[0], given.get("code", [""])[0])
            title, text = ("You are signed in", "Close this page and go back to SkillAsk to pick a model.") if good else ("The sign-in didn’t work", "Close this page, go back to SkillAsk and try again.")
            page = f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title><link rel="stylesheet" href="/style.css"><body class="back"><main><img src="/logo.svg" width="96" height="96" alt="SkillAsk"><h1>{title}</h1><p>{text}</p></main></body></html>'
            self.reply(page.encode("utf-8"), 200 if good else 400, TYPES[".html"])
        elif path in self.server.files:
            file = self.server.files[path]
            self.reply(file.read_bytes(), 200, TYPES[file.suffix])
        else:
            raise WebError(404, "not found")

    def post(self, path: str) -> None:
        if path == "/api/think":
            self.reply(self.server.think(self.body(), self.gone))
        elif path == "/api/talk":
            self.reply(self.server.talk(self.body(), self.gone))
        elif path == "/api/run":
            self.reply(self.server.run(self.body()))
        elif path == "/api/jobs":
            self.reply(self.server.jobs(self.body()))
        elif path == "/api/qwen":
            self.reply(self.server.qwen(self.body()))
        elif path == "/api/brain":
            self.reply(self.server.brain(self.body()))
        elif path == "/api/route":
            self.reply(self.server.route(self.body()))
        else:
            raise WebError(405 if path in self.server.files or path.startswith("/api/") else 404, "not found")

    def do_GET(self) -> None:
        self.handle_safely(self.get)

    do_HEAD = do_GET

    def do_POST(self) -> None:
        self.handle_safely(self.post)


def version() -> str:
    try:
        return metadata.version("skillask")
    except metadata.PackageNotFoundError:
        return "unknown"


def _stop(*_: Any) -> None:
    raise KeyboardInterrupt


def serve(port: int = PORT, provider: str = "", model: str = "") -> int:
    """Runs until Ctrl+C or a request to end."""
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, _stop)
    with Server(port, provider, model) as server:
        state = server.models()
        print(f"SkillAsk is at http://127.0.0.1:{server.server_port}  (Ctrl+C stops it)")
        if not server.files:
            print("The app's pages were not found, so only the API is there.")
        if state["ready"]:
            chosen = state["chosen"]
            print(f"Model: {chosen['model']} ({chosen['label']})" + ("" if chosen["local"] else ". Requests LEAVE this computer."))
        else:
            print(f"No model yet: {state['message']}")
        sys.stdout.flush()
        try:
            server.serve_forever(poll_interval=0.2)
        except KeyboardInterrupt:
            print("\nStopped.")
    return 0
