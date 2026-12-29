"""Environment and folder lookup. Real environment variables win over ``<home>/.env``."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

# Hook argument that marks an installation without PostToolUse and Stop enforcement.
ROUTER_ONLY = "--router-only"


PACKED_SKILLS = Path(__file__).resolve().parent / "_skills"  # only there when installed without the repository


def default_home() -> Path:
    """The copy of the repository, or ``~/.skillgate`` when only the package is installed (for example with uvx)."""
    copy = Path(__file__).resolve().parents[2]
    return copy if (copy / "registry" / "skills").is_dir() else Path.home() / ".skillgate"


def default_registry(folder: Path) -> Path:
    own = folder / "registry" / "skills"
    return own if own.is_dir() or not PACKED_SKILLS.is_dir() else PACKED_SKILLS


def home() -> Path:
    value = os.environ.get("SKILLGATE_HOME")
    return Path(value).expanduser().absolute() if value else default_home()


@lru_cache(maxsize=4)
def _dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return values
    for raw in text.splitlines():
        line = raw.strip().removeprefix("export ").lstrip()
        key, separator, value = line.partition("=")
        if not separator or line.startswith("#"):
            continue
        value = value.strip()
        if value[:1] in ("'", '"') and value.find(value[0], 1) > 0:
            value = value[1 : value.find(value[0], 1)]
        elif value.startswith("#"):
            value = ""
        else:
            value = value.split(" #", 1)[0].rstrip()
        values[key.strip()] = value
    return values


def setting(name: str) -> str:
    if name in os.environ:
        return os.environ[name]
    return _dotenv(home() / ".env").get(name, "")


def _folder(name: str, default: str) -> Path:
    value = setting(name)
    # A relative value is relative to SKILLGATE_HOME, not to whatever project is open.
    return home() / (Path(value).expanduser() if value else default)


def registry_dir() -> Path:
    return _folder("SKILLGATE_REGISTRY", "") if setting("SKILLGATE_REGISTRY") else default_registry(home())


def log_dir() -> Path:
    return _folder("SKILLGATE_LOG_DIR", "logs")


def state_dir() -> Path:
    return _folder("SKILLGATE_STATE_DIR", ".skillgate/state")


def disabled() -> bool:
    return setting("SKILLGATE_DISABLED").strip().lower() in ("1", "true", "yes", "on")
