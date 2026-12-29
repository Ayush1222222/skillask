"""Plain data types shared by the router stages.

These are not dataclasses on purpose: importing `dataclasses` pulls in `inspect`, which costs a
hook process more than the routing itself. `vars()` gives their fields.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any


class SkillNotFound(KeyError):
    """The requested skill id is invalid, missing or malformed."""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else "skill not found"


class Record:
    """Keyword-only fields from the class body. List and dict defaults are copied per instance."""

    def __init__(self, **values: Any):
        for name in type(self).__annotations__:
            if name in values:
                setattr(self, name, values.pop(name))
            elif hasattr(type(self), name):
                default = getattr(type(self), name)
                setattr(self, name, default.copy() if isinstance(default, (list, dict, set)) else default)
            else:
                raise TypeError(f"{type(self).__name__} needs {name}")
        if values:
            raise TypeError(f"{type(self).__name__} has no field {next(iter(values))}")

    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(f'{k}={v!r}' for k, v in vars(self).items())})"

    def __eq__(self, other: object) -> bool:
        return type(self) is type(other) and vars(self) == vars(other)

    __hash__ = None  # type: ignore[assignment]


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


class Skill(Record):
    id: str
    name: str
    description: str
    kind: str = "skill"
    triggers_positive: list[str] = []
    triggers_negative: list[str] = []
    file_signals: list[str] = []
    verification_rules: list[dict[str, Any]] = []
    body: str = ""
    path: Path = Path()
    removed: list[str] = []  # what the sanitizer took out


class RouteResult(Record):
    """`confidence` is the evidence for the top candidate, so an abstention has a low value."""

    selected_skills: list[str] = []
    confidence: float = 0.0
    reason: str = ""
    candidates: list[dict[str, Any]] = []
    latency_ms: float = 0.0
    decided_by: str = "deterministic"
    injected_tokens: int = 0
    tokens_saved: int = 0
    workspace_signals: dict[str, Any] = {}
