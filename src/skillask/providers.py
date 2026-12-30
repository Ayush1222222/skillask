"""Where the asking model runs, and how to talk to it. Standard library only.

Two rules hold everywhere in this file:
1. The automatic choice only looks at this computer. Anything paid or remote has to be named by the owner in the
   environment, in .env or on the command line.
2. A key goes into one request header and nowhere else: not into errors, URLs, `repr()` or results.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import re
import socket
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from . import paths

KINDS = ("auto", "ollama", "openai", "anthropic", "openrouter", "groq", "gemini", "mistral", "deepseek", "claude-code")
# Services that speak the OpenAI protocol. Naming one is enough: the address is known, and the key goes only there.
SERVICES = {"openai": ("OpenAI", "https://api.openai.com/v1"), "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
            "groq": ("Groq", "https://api.groq.com/openai/v1"), "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
            "mistral": ("Mistral", "https://api.mistral.ai/v1"), "deepseek": ("DeepSeek", "https://api.deepseek.com/v1")}
CLAUDE = "claude-sonnet-5-6"  # the model behind the asking results in the paper
SUGGESTED = "qwen3.5:4b"  # see docs/LOCAL_MODELS.md
OLLAMA = "http://127.0.0.1:11434"
ANTHROPIC = "https://api.anthropic.com/v1/messages"
# Programs that speak the OpenAI protocol, at the address each one uses unless it is told otherwise.
SERVERS = (("LM Studio", "http://127.0.0.1:1234/v1"), ("Jan", "http://127.0.0.1:1337/v1"),
           ("llama.cpp", "http://127.0.0.1:8080/v1"), ("vLLM", "http://127.0.0.1:8000/v1"))

PROBE = 1.5  # seconds to wait for a server on this computer to list its models
CONNECT = 5.0
LISTING = 15.0  # seconds for a service to list its models
TRIES = 3  # attempts to connect. A request that was sent is never repeated: it may have cost money
MAX_REPLY = 2_000_000
MAX_ANSWER = 1500  # tokens, enough for four questions and the brief
MAX_THINKING = 8000  # tokens, for models that think before they answer and can't be told not to
CONTEXT = (8192, 16384)  # Ollama cuts off what doesn't fit without saying so, so the size is always set


class BrainError(RuntimeError):
    """The model couldn't be asked. The message is safe to show to anyone."""


class NotReady(BrainError):
    """There is no model to ask. The message says what to do about it."""


class BadAnswer(BrainError):
    """The model answered with something that can't be used."""


class Status(BrainError):
    MEANING = {400: "it refused the request. The key, the credit or this model may be the reason", 413: "the request is too large for this model or account", 401: "the key was refused", 403: "the key was refused", 404: "it doesn't know this model or address",
               402: "the account has no credit left", 429: "it is too busy or a limit was reached"}

    def __init__(self, code: int):
        self.code = code
        super().__init__(f"{self.MEANING.get(code, 'it reported an error')} (HTTP {code})")


@dataclass(frozen=True)
class Provider:
    kind: str
    label: str
    model: str
    local: bool  # False means the request leaves this computer
    url: str = field(default="", repr=False)
    key: str = field(default="", repr=False)

    def public(self) -> dict[str, Any]:
        """What anyone may see. The address and the key aren't part of it."""
        return {"provider": self.kind, "label": self.label, "model": self.model, "local": self.local}


@dataclass(frozen=True)
class Found:
    """A model server that answered on this computer."""

    kind: str
    label: str
    url: str
    models: tuple[str, ...]


# --------------------------------------------------------------------------- HTTP


def fetch(url: str, headers: dict[str, str], body: Any = None, *, seconds: float, tries: int = 1,
          stopped: Callable[[], bool] | None = None) -> Any:
    """One JSON request. `seconds` is real time for the whole of it, however slowly the bytes arrive.

    `http.client` is used because it ignores proxy settings and never follows a redirect, so neither the request nor
    the key can end up somewhere else. Closing the connection also makes a local server stop working on the answer.
    """
    parts, end = urlsplit(url), time.monotonic() + seconds
    kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    for attempt in range(1, tries + 1):
        connection = kind(parts.hostname or "", parts.port, timeout=min(CONNECT, seconds))
        try:
            connection.connect()
            break
        except (OSError, ValueError):
            connection.close()
            if attempt == tries or time.monotonic() > end:
                raise BrainError("could not connect to it") from None
            time.sleep(0.4 * attempt)
    line, finished, reason = connection.sock, threading.Event(), []
    line.settimeout(seconds)

    def watch() -> None:
        while not finished.wait(0.1):
            late = time.monotonic() > end
            if late or (stopped and stopped()):
                reason.append(f"no answer within {seconds:.0f} seconds" if late else "it was cancelled")
                try:
                    line.shutdown(socket.SHUT_RDWR)
                except (OSError, ValueError):
                    pass
                return

    threading.Thread(target=watch, daemon=True, name="skillask-deadline").start()
    try:
        data = None if body is None else json.dumps(body).encode("utf-8")
        connection.request("POST" if data else "GET", (parts.path or "/") + (f"?{parts.query}" if parts.query else ""), data,
                           {"content-type": "application/json", "user-agent": "skillask", "connection": "close", **headers})
        with connection.getresponse() as reply:
            code, text = reply.status, reply.read(MAX_REPLY + 1)
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        raise BrainError(reason[0] if reason else "the connection broke") from None
    finally:
        finished.set()
        connection.close()
    if reason:
        raise BrainError(reason[0])
    if code != 200:
        raise Status(code)
    if len(text) > MAX_REPLY:
        raise BadAnswer("the reply was too large")
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        raise BadAnswer("the reply was not JSON") from None


# --------------------------------------------------------------------------- what runs on this computer


def _loopback(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.lower() == "localhost"


def _address(text: str, port: int | None = None) -> tuple[str, bool]:
    """A server address in one form, and whether it is this computer. Never repeats a bad address, it may hold a key."""
    text = text.strip().rstrip("/")
    try:
        parts = urlsplit(text if "://" in text else f"http://{text}")
        host, port = parts.hostname or "", parts.port or port
    except ValueError:
        parts, host = None, ""
    if not parts or not host or parts.scheme not in ("http", "https") or parts.username or parts.password or parts.query or parts.fragment:
        raise NotReady("the model server's address must look like http://127.0.0.1:1234/v1, without a name, key or ? in it")
    host = "127.0.0.1" if host in ("0.0.0.0", "::", "localhost") else host  # Windows tries "localhost" over IPv6 first
    shown = f"[{host}]" if ":" in host else host
    return f"{parts.scheme}://{shown}{f':{port}' if port else ''}{parts.path}", _loopback(host)


def _items(reply: Any, name: str) -> list[dict[str, Any]]:
    items = reply.get(name) if isinstance(reply, dict) else None
    if not isinstance(items, list):
        raise BadAnswer("it isn't a model server")
    return [i for i in items if isinstance(i, dict)]


def is_remote(model: dict[str, Any]) -> bool:
    """Ollama lists its cloud models next to the installed ones, but they run on somebody else's computer."""
    return bool(model.get("remote_host") or model.get("remote_model")) or cloud_name(str(model.get("name", "")))


def cloud_name(name: str) -> bool:
    return bool(re.search(r"[:-]cloud$", name.lower()))


def ollama_models(url: str, seconds: float = PROBE) -> list[str]:
    """Installed models that can chat and run on that computer itself, the newest first."""
    names = []
    for m in _items(fetch(f"{url}/api/tags", {}, seconds=seconds), "models"):
        can = m.get("capabilities")
        name = str(m.get("name") or "")
        if name and not is_remote(m) and "embed" not in name.lower() and (not isinstance(can, list) or "completion" in can):
            names.append(name)
    return names


def openai_models(url: str, key: str = "", seconds: float = PROBE) -> list[str]:
    names = [str(m.get("id") or "") for m in _items(fetch(f"{url}/models", _bearer(key), seconds=seconds), "data")]
    return [n for n in names if n and "embed" not in n.lower()]


def _own_ollama() -> str:
    """Ollama's address on this computer. An OLLAMA_HOST somewhere else is left alone."""
    try:
        url, local = _address(paths.setting("OLLAMA_HOST") or OLLAMA, 11434)
    except NotReady:
        return OLLAMA
    return url if local else OLLAMA


def find(ollama_only: bool = False) -> list[Found]:
    """The model servers that answer on this computer, Ollama first. No key is sent."""
    def look(place: tuple[str, str, str]) -> Found | None:
        kind, label, url = place
        try:
            return Found(kind, label, url, tuple(ollama_models(url) if kind == "ollama" else openai_models(url)))
        except BrainError:
            return None

    places = [("ollama", "Ollama", _own_ollama()), *(("openai", label, url) for label, url in SERVERS if not ollama_only)]
    with ThreadPoolExecutor(len(places)) as pool:
        return [f for f in pool.map(look, places) if f]


# --------------------------------------------------------------------------- services with a key

_NO_TALK = re.compile(r"embed|whisper|tts|audio|speech|voice|transcri|realtime|live|image|imagen|dall-e|sora|veo|video|lyria|moderat|guard|rerank|ocr|robotics|aqa|davinci|babbage|turbo-instruct", re.I)


def service(kind: str, key: str, model: str) -> Provider:
    """One service, from what the person chose in the app. Settings, `.env` and the environment play no part."""
    if kind == "anthropic":
        return Provider(kind, "Anthropic", model, False, ANTHROPIC, key)
    label, address = SERVICES[kind]
    return Provider("openai", label, model, False, address, key)


def service_models(kind: str, key: str) -> list[str]:
    """The models a key can use, without those that don't answer in text. Raises Status when the key is refused."""
    at = service(kind, key, "")
    if kind == "anthropic":
        return [str(m["id"]) for m in _items(fetch(ANTHROPIC.replace("/messages", "/models?limit=1000"), _anthropic(key), seconds=LISTING), "data") if m.get("id")]
    if kind == "openrouter":  # shows its list to anyone, so the key is checked on its own
        fetch(f"{at.url}/key", _bearer(key), seconds=LISTING)
    try:
        found = _items(fetch(f"{at.url}/models", _bearer(key), seconds=LISTING), "data")
    except Status as error:
        raise (Status(401) if error.code == 400 else error) from None  # Google says 400 to a wrong key
    names = []
    for m in sorted(found, key=lambda m: -m["created"] if isinstance(m.get("created"), int) else 0):
        name, can, out = str(m.get("id") or "").removeprefix("models/"), m.get("capabilities"), m.get("architecture")
        if not name or isinstance(can, dict) and can.get("completion_chat") is False:
            continue
        if isinstance(out, dict) and isinstance(out.get("output_modalities"), list):
            talks = out["output_modalities"] == ["text"]
        else:
            talks = not _NO_TALK.search(name)
        if talks:
            names.append(name)
    return list(dict.fromkeys(names))


# --------------------------------------------------------------------------- choosing


def _pick(models: tuple[str, ...] | list[str], wanted: str) -> str:
    """The wanted model if it's there, or without a wish the suggested one or else the first."""
    if wanted:
        return next((m for m in (wanted, f"{wanted}:latest") if m in models), "")
    return SUGGESTED if SUGGESTED in models else next(iter(models), "")


def choose(kind: str = "", model: str = "") -> Provider:
    """The provider to use. The arguments win over the settings. Raises NotReady with what to do."""
    configured = (paths.setting("SKILLASK_PROVIDER") or "auto").strip().lower()
    kind = (kind or configured).strip().lower()
    if kind not in KINDS:
        raise NotReady(f"SKILLASK_PROVIDER must be one of: {', '.join(KINDS)}")
    if kind == configured:
        model = model or paths.setting("SKILLASK_MODEL").strip()
    base = paths.setting("SKILLASK_BASE_URL").strip()
    if kind == "claude-code":
        return Provider(kind, "Claude Code", model or CLAUDE, False)
    if kind == "anthropic":
        # SKILLASK_API_KEY belongs to the service named in the settings, so it isn't sent to one named on the command line.
        key = paths.setting("ANTHROPIC_API_KEY").strip() or (paths.setting("SKILLASK_API_KEY").strip() if configured == kind else "")
        if not key:
            raise NotReady("ANTHROPIC_API_KEY is not set")
        return Provider(kind, "Anthropic API", model or CLAUDE, False, ANTHROPIC, key)
    if kind == "auto":
        if base:
            raise NotReady("SKILLASK_BASE_URL is set, so SKILLASK_PROVIDER must say what it is: openai or ollama")
        own = find(ollama_only=True)
        if any(_pick(f.models, model) for f in own):  # Windows needs over a second to see that nobody is at an address
            return _automatic(model, own)
        return _automatic(model, find())
    if kind == "ollama":
        # The base address may belong to the other kind of server when --provider overrules the settings.
        return _ollama(base if configured == "ollama" and base else paths.setting("OLLAMA_HOST") or OLLAMA, model)
    key = paths.setting("SKILLASK_API_KEY").strip() if configured == kind else ""
    if kind in SERVICES and not (kind == "openai" and (base or not key)):
        label, address = SERVICES[kind]
        if base:
            raise NotReady(f"{label}'s address is known, so remove SKILLASK_BASE_URL. For another address use SKILLASK_PROVIDER=openai")
        if not key:
            raise NotReady(f"SKILLASK_API_KEY is not set. It must hold your {label} key, with SKILLASK_PROVIDER={kind}")
        if not model:
            raise NotReady(f"set SKILLASK_MODEL to the {label} model to use. SkillAsk never picks a paid model for you")
        return Provider("openai", label, model, False, address, key)
    if not (base and configured in ("openai", "auto")):
        return _automatic(model, [f for f in find() if f.kind == "openai"])
    return _openai(base, model)


def _automatic(model: str, found: list[Found]) -> Provider:
    for server in found:
        if picked := _pick(server.models, model):
            return Provider(server.kind, server.label, picked, True, server.url)
    if model and any(f.models for f in found):
        raise NotReady(f"the model {model} isn't installed here. See what is: skillask models")
    if any(f.kind == "ollama" for f in found):
        raise NotReady(f"Ollama is running but has no model. Run: ollama pull {model or SUGGESTED}")
    if found:
        raise NotReady(f"{found[0].label} is running but has no model loaded. Load one there first")
    raise NotReady(f"no model is running on this computer. Start Ollama and run: ollama pull {model or SUGGESTED}")


def _ollama(address: str, model: str) -> Provider:
    url, local = _address(address, 11434)
    try:
        models = ollama_models(url, PROBE if local else CONNECT)
    except BrainError as error:
        raise NotReady(f"Ollama doesn't answer: {error}. Start Ollama and run: ollama pull {model or SUGGESTED}") from None
    if cloud_name(model):
        return Provider("ollama", "Ollama cloud", model, False, url)
    if picked := _pick(models, model):
        return Provider("ollama", "Ollama", picked, local, url)
    raise NotReady(f"Ollama has no model {model}. Run: ollama pull {model}" if model else f"Ollama has no model. Run: ollama pull {SUGGESTED}")


def _openai(address: str, model: str) -> Provider:
    url, local = _address(address)
    key = paths.setting("SKILLASK_API_KEY").strip()
    if key and not local and not url.startswith("https://"):
        raise NotReady("the key would travel unprotected: use an https:// address, or remove SKILLASK_API_KEY")
    if not model and not local:
        raise NotReady("set SKILLASK_MODEL to the model to use there. SkillAsk never picks a remote model for you")
    if not model:
        try:
            model = _pick(openai_models(url, key), "")
        except BrainError as error:
            raise NotReady(f"the model server in SKILLASK_BASE_URL doesn't answer: {error}") from None
        if not model:
            raise NotReady("the model server in SKILLASK_BASE_URL has no model loaded")
    label = "Model server on this computer" if local else urlsplit(url).hostname or ""
    return Provider("openai", label, model, local, url, key)


# --------------------------------------------------------------------------- asking


def _bearer(key: str) -> dict[str, str]:
    return {"authorization": f"Bearer {key}"} if key else {}


def _anthropic(key: str) -> dict[str, str]:
    return {"x-api-key": key, "anthropic-version": "2026-10-21"}


def _plain(schema: Any) -> Any:
    """The form without counts and limits, which services refuse. They are said in words instead, and the answer is checked anyway."""
    if isinstance(schema, list):
        return [_plain(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    limits = {k: schema[k] for k in ("minItems", "maxItems", "minimum", "maximum") if k in schema}
    out = {k: {name: _plain(s) for name, s in v.items()} if k == "properties" else _plain(v) for k, v in schema.items() if k not in limits}
    if "enum" in out and "type" not in out:
        out["type"] = "string"
    if limits:
        low, high = limits.get("minItems", limits.get("minimum")), limits.get("maxItems", limits.get("maximum"))
        what = " items" if "minItems" in limits or "maxItems" in limits else ""
        out["description"] = (f"exactly {low}" if low == high else f"{low} to {high}" if None not in (low, high) else f"at least {low}" if high is None else f"at most {high}") + what
    return out


def _with_form(messages: list[dict[str, str]], schema: dict[str, Any]) -> list[dict[str, str]]:
    return [*messages[:-1], messages[-1] | {"content": f"{messages[-1]['content']}\n\nAnswer with one JSON object that fits this JSON schema, and nothing around it:\n{json.dumps(schema)}"}]


def _text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BadAnswer("the answer was empty")
    return value


def _ask_ollama(p: Provider, messages: list[dict[str, str]], schema: dict[str, Any], options: dict[str, Any]) -> str:
    # Counted on the safe side: English is about four characters for each token, many other languages fewer.
    need = sum(len(m["content"].encode("utf-8")) for m in messages) // 3 + MAX_ANSWER
    room = next((size for size in CONTEXT if size >= need), 0)
    if not room:
        raise BrainError("the request is too long for a local model")
    body = {"model": p.model, "messages": messages, "stream": False, "think": False, "format": schema,
            "options": {"num_ctx": room, "num_predict": MAX_ANSWER, "temperature": 0}}
    try:
        reply = fetch(f"{p.url}/api/chat", {}, body, tries=TRIES, **options)
    except Status as error:
        if error.code != 400:
            raise
        # Some models only work while thinking. Their thoughts come back apart from the answer.
        del body["think"]
        body["options"]["num_predict"] = room - need + MAX_ANSWER
        reply = fetch(f"{p.url}/api/chat", {}, body, tries=TRIES, **options)
    if reply.get("done_reason") == "length":
        raise BadAnswer("the answer was cut off")
    return _text(reply["message"]["content"])


def _ask_openai(p: Provider, messages: list[dict[str, str]], schema: dict[str, Any], options: dict[str, Any]) -> str:
    # OpenAI's own newer models only know the second name, most local servers only the first.
    limit = "max_completion_tokens" if (urlsplit(p.url).hostname or "").endswith("openai.com") else "max_tokens"
    body: dict[str, Any] = {"model": p.model, "messages": messages, "stream": False, limit: MAX_THINKING}
    if not p.local:
        schema = _plain(schema)
        body["messages"] = _with_form(messages, schema)
    # Not every service or model can be held to a form. A refused request costs nothing, so the next one asks for less.
    # The form is in the message too, and the answer is checked.
    forms: list[dict[str, Any]] = [{"response_format": {"type": "json_schema", "json_schema": {"name": "questions", "strict": True, "schema": schema}}}, {"response_format": {"type": "json_object"}}, {}]
    if "deepseek" in (urlsplit(p.url).hostname or ""):
        forms = forms[1:]  # it only knows the second
    elif p.local:
        forms = [forms[0], forms[2]]
    for form in forms:
        try:
            reply = fetch(f"{p.url}/chat/completions", _bearer(p.key), body | form, tries=TRIES, **options)
            break
        except Status as error:
            if error.code not in (400, 422) or not form:
                raise
    choice = reply["choices"][0]
    if choice.get("finish_reason") == "length":
        raise BadAnswer("the answer was cut off")
    if choice.get("finish_reason") == "content_filter" or choice["message"].get("refusal"):
        raise BrainError("the model refused to answer")
    return _text(choice["message"]["content"])


def _ask_anthropic(p: Provider, messages: list[dict[str, str]], schema: dict[str, Any], options: dict[str, Any]) -> str:
    body = {"model": p.model, "max_tokens": MAX_THINKING, "system": messages[0]["content"], "messages": messages[1:],
            "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": _plain(schema)}}}
    try:
        reply = fetch(p.url, _anthropic(p.key), body, tries=TRIES, **options)
    except Status as error:
        if error.code != 400:
            raise
        del body["output_config"]["effort"]  # older models don't know it
        reply = fetch(p.url, _anthropic(p.key), body, tries=TRIES, **options)
    if reply.get("stop_reason") == "refusal":
        raise BrainError("the model refused to answer")
    if reply.get("stop_reason") != "end_turn":
        raise BadAnswer("the answer was cut off or did not fit the form")
    return _text("".join(block["text"] for block in reply["content"] if block.get("type") == "text"))


ASK = {"ollama": _ask_ollama, "openai": _ask_openai, "anthropic": _ask_anthropic}


def ask(p: Provider, messages: list[dict[str, str]], schema: dict[str, Any], *, seconds: float,
        stopped: Callable[[], bool] | None = None) -> str:
    """The model's answer as text. The first message is the system prompt."""
    try:
        return ASK[p.kind](p, messages, schema, {"seconds": seconds, "stopped": stopped})
    except (KeyError, IndexError, TypeError, AttributeError):
        raise BadAnswer("the reply had an unknown form") from None


# --------------------------------------------------------------------------- reading what comes back


def extract(text: str) -> dict[str, Any]:
    """The JSON object in an answer that may also hold thoughts, a code fence or chatter."""
    text = re.sub(r"<think(?:ing)?>.*?</think(?:ing)?>", "", text, flags=re.S | re.I)
    decoder, at, tries = json.JSONDecoder(), text.find("{"), 0
    while at >= 0 and tries < 50:
        tries += 1
        try:
            value, _ = decoder.raw_decode(text, at)
            if isinstance(value, dict) and "questions" in value:
                return value
        except (ValueError, RecursionError):
            pass
        at = text.find("{", at + 1)
    raise BadAnswer('it must be one JSON object with "questions" and "brief"')
