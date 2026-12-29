"""Per-session state files: ``<state dir>/<session id>.json``.

Claude Code can run several hook processes for one session at once (parallel edits), so
every read-modify-write happens under a small lock file and every write is atomic.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import paths

LOCK_WAIT = 3.0
LOCK_STALE = 10.0
MAX_AGE = 7 * 24 * 3600
_RESERVED = re.compile(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?\Z")

State = dict[str, Any]


def safe_name(session_id: str) -> str:
    """File-name-safe id. Altered ids get a hash so that two ids cannot collide."""
    clean = re.sub(r"[^A-Za-z0-9_-]", "_", session_id)[:100]
    if clean == session_id and not _RESERVED.match(clean):
        return clean
    import hashlib  # rarely needed: real session ids are UUIDs

    digest = hashlib.sha256(session_id.encode("utf-8", "surrogatepass")).hexdigest()[:10]
    return f"s_{clean[:80]}_{digest}"


def state_path(session_id: str) -> Path:
    return paths.state_dir() / f"{safe_name(session_id)}.json"


def new_state(session_id: str, prompt_id: str | None, cwd: str) -> State:
    return {
        "session_id": session_id,
        "prompt_id": prompt_id,
        "cwd": cwd,
        "active_skill": None,
        "files": [],
        "baselines": {},  # normcased path -> skillgate.verifier.make_baseline of the original
        "stop_blocks": 0,
        "updated_at": "",
    }


def _retry(action: Callable[[], Any]) -> Any:
    """Windows refuses to replace or open a file while another process holds it."""
    for attempt in range(40):
        try:
            return action()
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.025)


def _read(path: Path) -> State | None:
    try:
        data = json.loads(_retry(lambda: path.read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        return None
    if not isinstance(data.get("stop_blocks"), int):
        return None
    return data


def _write(path: Path, state: State) -> None:
    state["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temp.write_text(json.dumps(state, ensure_ascii=True, indent=1), encoding="utf-8")
        _retry(lambda: os.replace(temp, path))
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def _locked(path: Path) -> Iterator[None]:
    lock = path.with_name(path.name + ".lock")
    deadline = time.monotonic() + LOCK_WAIT
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except (FileExistsError, PermissionError) as exc:
            try:
                if time.time() - lock.stat().st_mtime > LOCK_STALE:
                    lock.unlink(missing_ok=True)
            except OSError:
                pass
            if time.monotonic() > deadline:
                raise TimeoutError(f"state is locked: {lock}") from exc
            time.sleep(0.01)
    try:
        yield
    finally:
        try:
            _retry(lambda: lock.unlink(missing_ok=True))
        except OSError:
            pass  # becomes stale and is removed later


def load(session_id: str) -> State | None:
    return _read(state_path(session_id)) if session_id else None


def begin_prompt(session_id: str, prompt_id: str | None, cwd: str) -> None:
    """Replace the session's state. The block count survives only for the same prompt."""
    path = state_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _locked(path):
        previous = _read(path)
        state = new_state(session_id, prompt_id, cwd)
        if previous and prompt_id and previous.get("prompt_id") == prompt_id:
            state["stop_blocks"] = previous["stop_blocks"]
        _write(path, state)


def update(session_id: str, prompt_id: str | None, change: Callable[[State], None]) -> State | None:
    """Apply ``change`` under the lock. Returns None if the state is missing or stale."""
    path = state_path(session_id)
    if not path.exists():
        return None
    with _locked(path):
        state = _read(path)
        if state is None or is_stale(state, prompt_id):
            return None
        change(state)
        _write(path, state)
        return state


def is_stale(state: State, prompt_id: str | None) -> bool:
    known = state.get("prompt_id")
    return bool(known and prompt_id and known != prompt_id)


def prune(max_age: float = MAX_AGE) -> None:
    """Delete old state files. Only touches JSON files that are really SkillGate state."""
    cutoff = time.time() - max_age
    for path in paths.state_dir().glob("*.json*"):
        try:
            if path.stat().st_mtime >= cutoff:
                continue
            if path.name.endswith((".json.lock", ".tmp")):
                path.unlink()
            elif path.suffix == ".json":
                state = _read(path)
                if state and "session_id" in state and "active_skill" in state:
                    path.unlink()
        except OSError:
            continue
