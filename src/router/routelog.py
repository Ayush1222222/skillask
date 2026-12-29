"""Append one JSON line per decision, safely across processes."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

LOCK_WAIT = 0.3


def _try_lock(handle: int) -> bool:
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


def append_line(path: Path, record: dict[str, Any], wait: float = LOCK_WAIT) -> bool:
    """Append mode alone can interleave on Windows, so writers take turns on a lock file.

    Returns False, and drops the line, if the log cannot be written in time. Never raises.
    """
    data = (json.dumps(record, ensure_ascii=True, default=str) + "\n").encode("ascii")
    lock = None
    try:
        os.makedirs(path.parent, exist_ok=True)
        lock = os.open(str(path) + ".lock", os.O_RDWR | os.O_CREAT)
        give_up = time.monotonic() + wait
        while not _try_lock(lock):
            if time.monotonic() > give_up:
                return False
            time.sleep(0.005)
        target = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0))
        try:
            os.write(target, data)
        finally:
            os.close(target)
        return True
    except (OSError, ValueError):
        return False
    finally:
        if lock is not None:
            os.close(lock)  # closing releases the lock
