"""``skillgate daemon``: keep the offline router loaded for the prompt hook.

Runs in the foreground until it is stopped, idle, or its source code changes. It only answers
callers whose router settings and source folder equal its own; everyone else is told to route
in-process. The registry needs no watching, because ``route()`` rescans it on every call.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from . import daemon_client as client
from . import state

TICK = 0.5
MAX_CONNECTIONS = 32
READ_TIMEOUT = 2.0


class DaemonError(Exception):
    """The daemon cannot start or stop; the message says why."""


# --------------------------------------------------------------------------- private files


def _windows_sid() -> str:
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    done = subprocess.run(
        [str(system / "whoami.exe"), "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=15, check=True
    )
    sid = done.stdout.strip().rsplit(",", 1)[-1].strip('"')
    if not sid.startswith("S-1-"):
        raise ValueError("cannot read the current user's SID")
    return sid


def make_private(folder: Path) -> None:
    """Create the folder so that only the current user can open it or the files in it."""
    try:
        if os.name == "nt":
            folder.mkdir(parents=True, exist_ok=True)  # with mode=0o700 Python adds more accounts
            # chmod does nothing useful here, and drives other than C: are often open to all users.
            system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
            subprocess.run(
                [str(system / "icacls.exe"), str(folder), "/inheritance:r", "/grant:r", f"*{_windows_sid()}:(OI)(CI)F",
                 # On some computers a new folder also names SYSTEM, Administrators and "owner rights" directly.
                 "/remove:g", "*S-1-5-18", "*S-1-5-32-544", "*S-1-3-4"],
                capture_output=True, timeout=15, check=True,
            )
        else:
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(folder, 0o700)
            info = folder.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError("other users can access it")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise DaemonError(f"cannot make {folder} private: {exc}") from exc


def _open_private(path: Path, flags: int) -> int:
    return os.open(path, flags | os.O_CREAT, 0o600)


def _take_lock(folder: Path) -> int:
    handle = _open_private(folder / "daemon.lock", os.O_RDWR)
    deadline = time.monotonic() + 1.0  # a hook that is checking the lock holds it for an instant
    while not client.try_lock(handle):
        if time.monotonic() > deadline:
            os.close(handle)
            raise DaemonError("a daemon is already running; stop it with: skillgate daemon --stop")
        time.sleep(0.02)
    return handle


# --------------------------------------------------------------------------- settings and code


def source_stamp() -> dict[str, tuple[int, int]]:
    """Every Python file the hooks and router run, with its time and size."""
    found = {}
    for package in ("router", "skillgate"):
        with os.scandir(Path(client.source_dir()) / package) as entries:
            for entry in entries:
                if entry.name.endswith(".py"):
                    info = entry.stat()
                    found[f"{package}/{entry.name}"] = (info.st_mtime_ns, info.st_size)
    return found


def effective_settings(settings: dict[str, str]) -> tuple[Any, dict[str, Any] | None]:
    """(router config, comparable form). None if a folder is relative, as its meaning depends on
    the caller's working directory. API keys are left out."""
    from router.config import RouterConfig

    config = RouterConfig.from_env(settings)
    plain: dict[str, Any] = {}
    for name, value in vars(config).items():
        if name == "keys":
            continue
        if isinstance(value, Path):
            if not value.is_absolute():
                return config, None
            value = os.path.normcase(os.path.abspath(value))
        plain[name] = value
    return config, plain


# --------------------------------------------------------------------------- server


class Daemon:
    def __init__(self, idle_minutes: float):
        self.stamp = source_stamp()  # before the router is imported
        self.source = client.source_dir()
        self.config, self.settings = effective_settings(client.caller_settings())
        if self.settings is None:
            raise DaemonError("SKILLGATE_* folders must be absolute paths to use the daemon")
        if self.config.embeddings not in ("off", "local") or self.config.reranker not in ("off", "local"):
            raise DaemonError("the daemon only serves offline routing; remote embeddings and rerankers must be off")
        self.config.keys = {}
        self.token = secrets.token_urlsafe(32)
        self.idle_seconds = idle_minutes * 60
        self.started = time.time()
        self.last_used = time.monotonic()
        self.served = self.declined = self.active = 0
        self.stopping = ""
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def warm_up(self) -> None:
        from router import engine, scoring, workspace  # noqa: F401 - imported to have them loaded

        engine.build_index(config=self.config)
        if self.config.embeddings == "local" or self.config.reranker == "local":
            from router import local_ir

            if local_ir.is_available():
                local_ir.warm_up_models()

    # -- requests

    def decline(self, reason: str) -> dict[str, Any]:
        with self.lock:
            self.declined += 1
        return {"ok": False, "reason": reason}

    def route(self, request: dict[str, Any]) -> dict[str, Any]:
        if source_stamp() != self.stamp:
            self.stopping = "the source code changed"
            return self.decline(self.stopping)
        if request.get("source") != self.source:
            return self.decline("different source folder")
        settings = request.get("settings")
        if not isinstance(settings, dict) or effective_settings(settings)[1] != self.settings:
            return self.decline("different settings")
        from router import load_skill, route

        self.last_used = time.monotonic()
        result = route(
            request.get("prompt"), request.get("cwd"), session_id=request.get("session_id"),
            prompt_id=request.get("prompt_id"), config=self.config,
        )
        skill = None
        if result.selected_skills:
            found = load_skill(result.selected_skills[0], self.config.registry_dir)
            skill = {"id": found.id, "name": found.name, "body": found.body}
        with self.lock:
            self.served += 1
        self.last_used = time.monotonic()
        return {"ok": True, "result": vars(result), "skill": skill}

    def answer(self, request: Any) -> dict[str, Any] | None:
        token = request.get("token") if isinstance(request, dict) else None
        if not isinstance(token, str) or not hmac.compare_digest(token.encode("utf-8", "replace"), self.token.encode()):
            return None
        op = request.get("op")
        if op == "route":
            return self.route(request)
        if op == "status":
            return {
                "ok": True, "pid": os.getpid(), "uptime_s": round(time.time() - self.started, 1),
                "idle_s": round(time.monotonic() - self.last_used, 1), "idle_limit_s": self.idle_seconds,
                "served": self.served, "declined": self.declined, "stale": source_stamp() != self.stamp,
            }
        if op == "stop":
            self.stopping = "stopped by request"
            return {"ok": True, "pid": os.getpid()}
        return {"ok": False, "reason": "unknown op"}

    def handle(self, connection: socket.socket) -> None:
        try:
            with connection:
                request = json.loads(client.read_line(connection, time.monotonic() + READ_TIMEOUT))
                try:
                    reply = self.answer(request)
                except Exception as exc:  # noqa: BLE001 - the caller then routes by itself
                    reply = self.decline(f"internal error: {type(exc).__name__}")
                if reply is not None:
                    connection.settimeout(READ_TIMEOUT)
                    connection.sendall(json.dumps(reply, default=str).encode("ascii") + b"\n")
        except (OSError, ValueError, RecursionError):
            pass  # the caller went away or sent nonsense
        finally:
            with self.lock:
                self.active -= 1
            self.slots.release()

    # -- lifetime

    def publish(self, path: Path, port: int) -> None:
        temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        info = {"port": port, "token": self.token, "pid": os.getpid(), "started": self.started}
        try:
            with os.fdopen(_open_private(temp, os.O_WRONLY | os.O_TRUNC), "w", encoding="utf-8") as handle:
                json.dump(info, handle)
            state._retry(lambda: os.replace(temp, path))
        finally:
            temp.unlink(missing_ok=True)

    def is_published(self, path: Path) -> bool:
        try:
            return json.loads(state._retry(path.read_bytes))["token"] == self.token
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def run(self, listener: socket.socket, path: Path) -> str:
        """Serve until there is a reason to stop, and return it."""
        listener.settimeout(TICK)
        next_check = 0.0
        while not self.stopping:
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                pass
            else:
                self.slots.acquire()
                with self.lock:
                    self.active += 1
                threading.Thread(target=self.handle, args=(connection,), daemon=True).start()
            now = time.monotonic()
            if now < next_check:
                continue
            next_check = now + TICK
            if not self.active and now - self.last_used > self.idle_seconds:
                self.stopping = "idle"
            elif not self.is_published(path):
                self.stopping = f"{path.name} was removed"
            elif source_stamp() != self.stamp:
                self.stopping = "the source code changed"
        listener.close()
        deadline = time.monotonic() + 5
        while self.active and time.monotonic() < deadline:
            time.sleep(0.01)
        return self.stopping


def serve(port: int = 0, idle_minutes: float = 30.0) -> str:
    """Run in the foreground. Returns the reason for stopping."""
    folder, path = client.folder(), client.discovery_file()
    daemon = Daemon(idle_minutes)
    make_private(folder)
    lock = _take_lock(folder)
    try:
        path.unlink(missing_ok=True)  # left by a crash
        daemon.warm_up()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                listener.bind(("127.0.0.1", port))
            except (OSError, OverflowError) as exc:
                raise DaemonError(f"cannot listen on port {port}: {exc}") from exc
            listener.listen(MAX_CONNECTIONS)
            daemon.last_used = time.monotonic()
            daemon.publish(path, listener.getsockname()[1])
            print(f"SkillGate daemon on 127.0.0.1:{listener.getsockname()[1]} (pid {os.getpid()})", flush=True)
            if threading.current_thread() is threading.main_thread():
                signal.signal(signal.SIGTERM, lambda *_: setattr(daemon, "stopping", "terminated"))
            try:
                return daemon.run(listener, path)
            except KeyboardInterrupt:
                return "interrupted"
            finally:
                if daemon.is_published(path):
                    state._retry(lambda: path.unlink(missing_ok=True))
    finally:
        os.close(lock)


def stop(wait: float = 10.0) -> str:
    if not client.is_running():
        return "SkillGate daemon is not running"
    if not (client.call("stop") or {}).get("ok"):
        raise DaemonError(f"the daemon does not answer; delete {client.discovery_file()} and it exits by itself")
    deadline = time.monotonic() + wait
    while client.is_running():
        if time.monotonic() > deadline:
            raise DaemonError("the daemon accepted the stop request but is still running")
        time.sleep(0.05)
    return "SkillGate daemon stopped"


def status_line() -> str:
    if not client.is_running():
        return "Daemon:   not running (optional; start with: skillgate daemon)"
    info = client.call("status")
    if not info or not info.get("ok"):
        return "Daemon:   running, but it does not answer; prompts are routed in-process"
    text = f"Daemon:   running (pid {info['pid']}, up {info['uptime_s']:.0f} s, {info['served']} routed, {info['declined']} declined)"
    return text + (", outdated code: it will exit" if info["stale"] else "")
