"""SkillGate router: decide which skill, if any, a prompt needs.

    from router import route, load_skill, load_registry, RouteResult, Skill

Attributes load lazily because the hook starts a fresh process on every prompt.
"""
from __future__ import annotations

import importlib

_EXPORTS = {
    "route": "engine",
    "load_skill": "engine",
    "load_registry": "engine",
    "build_index": "engine",
    "RouteResult": "models",
    "Skill": "models",
    "SkillNotFound": "models",
    "RouterConfig": "config",
}
_SUBMODULES = {"lint", "sanitizer", "config", "models", "engine", "workspace", "registry"}

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    if name in _EXPORTS:
        value = getattr(importlib.import_module(f".{_EXPORTS[name]}", __name__), name)
        globals()[name] = value
        return value
    if name in _SUBMODULES:
        return importlib.import_module(f".{name}", __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
