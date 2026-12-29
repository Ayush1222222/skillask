"""Ask a running ``skillgate daemon`` for a route. Used by the prompt hook.

Kept light: the point is to route without importing the router. Every problem returns None,
and the caller then routes in its own process. Nothing here ever starts a daemon.

Protocol: one JSON line each way over loopback TCP, authenticated by the token in
``<home>/.skillgate/daemon/daemon.json``. The daemon holds a lock on ``daemon.lock`` for as
long as it lives. Checking that lock first avoids both a slow connect to a dead port and
sending the token or prompt to a stranger who took over the port.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from . import paths

CONNECT_TIMEOUT = 0.3
TOTAL_TIMEOUT = 1.5  # with the in-process fallback this stays below the hook's own deadline
MAX_MESSAGE = 4 * 1024 * 1024

# What the router reads from the environment. API keys are deliberately absent: the daemon
# only serves the offline router, so it never needs them.
ROUTER_SETTINGS = (
    "SKILLGATE_HOME", "SKILLGATE_REGISTRY", "SKILLGATE_LOG_DIR", "SKILLGATE_CACHE_DIR", "SKILLGATE_EMBEDDINGS",
    "SKILLGATE_RERANKER", "SKILLGATE_RERANK_MODEL", "SKILLGATE_RERANK_TIMEOUT", "SKILLGATE_THRESHOLD",
    "SKILLGATE_LOG_PROMPTS",
)


def folder() -> Path:
    return paths.home() / ".skillgate" / "daemon"


def discovery_file() -> Path:
    return folder() / "daemon.json"


def source_dir() -> str:
    return os.path.normcase(os.path.realpath(Path(__file__).parents[1]))


def caller_settings() -> dict[str, str]:
    return {name: os.environ[name] for name in ROUTER_SETTINGS if name in os.environ}


def try_lock(handle: int) -> bool:
    """Lock the first byte without waiting. The system releases it when the process ends."""
    try:
        if os.name == "nt":
            import msvcrt

            os.lseek(handle, 0, os.SEEK_SET)
            msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def is_running() -> bool:
    try:
        handle = os.open(folder() / "daemon.lock", os.O_RDWR)
    except OSError:
        return False
    try:
        return not try_lock(handle)
    finally:
        os.close(handle)  # also releases the lock if we got it


def read_line(connection: Any, deadline: float) -> bytes:
    """Read up to a newline within the deadline. Raises OSError if that fails."""
    parts: list[bytes] = []
    size = 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("daemon connection timed out")
        connection.settimeout(remaining)
        part = connection.recv(65536)
        if not part:
            raise ConnectionError("connection closed early")
        parts.append(part)
        size += len(part)
        if part.endswith(b"\n"):
            return b"".join(parts)
        if size > MAX_MESSAGE:
            raise ConnectionError("message is too large")


def call(op: str, timeout: float = TOTAL_TIMEOUT, **fields: Any) -> dict[str, Any] | None:
    """Send one request. Returns the reply, or None if no daemon answered in time."""
    deadline = time.monotonic() + timeout
    try:
        info = json.loads(discovery_file().read_bytes())
        port, token = info["port"], info["token"]
        if not is_running():
            return None
        message = json.dumps({"token": token, "op": op, **fields}).encode("ascii") + b"\n"
        if len(message) > MAX_MESSAGE:
            return None
        import socket  # only paid for when a daemon exists

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
            connection.settimeout(min(CONNECT_TIMEOUT, timeout))
            connection.connect(("127.0.0.1", port))
            connection.settimeout(max(deadline - time.monotonic(), 0.01))
            connection.sendall(message)
            reply = json.loads(read_line(connection, deadline))
        return reply if isinstance(reply, dict) else None
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def route(prompt: str, cwd: str, session_id: str | None = None, prompt_id: str | None = None) -> dict[str, Any] | None:
    """Route through the daemon, or return None if the caller has to do it itself.

    The reply is ``{"result": <RouteResult fields>, "skill": {"id", "name", "body"} | None}``.
    """
    if not os.path.isabs(cwd):
        return None  # the daemon has another working directory
    reply = call(
        "route", prompt=prompt, cwd=cwd, session_id=session_id, prompt_id=prompt_id,
        settings=caller_settings(), source=source_dir(),
    )
    if not reply or not reply.get("ok") or not isinstance(reply.get("result"), dict):
        return None
    return reply
