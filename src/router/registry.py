"""Read and validate `<registry>/<id>.md` skill files."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from .models import Skill
from .sanitizer import sanitize, sanitize_line

MAX_FILE_BYTES = 256 * 1024
MAX_NODES = 5000  # stops YAML alias expansion bombs
ID_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.S)
_loader = None


class SkillFormatError(ValueError):
    pass


def _yaml_load(text: str) -> Any:
    global _loader
    import yaml  # imported here so a warm route never pays for it

    if _loader is None:
        _loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    try:
        return yaml.load(text, Loader=_loader)
    except (yaml.YAMLError, ValueError, RecursionError) as error:
        raise SkillFormatError(f"invalid YAML: {' '.join(str(error).split())[:200]}") from None


def _check_size(value: Any) -> None:
    stack, seen = [value], 0
    while stack:
        item = stack.pop()
        seen += 1
        if seen > MAX_NODES:
            raise SkillFormatError("frontmatter is too large")
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)


def read_bytes(path: str | Path) -> bytes:
    with open(path, "rb") as handle:
        return handle.read(MAX_FILE_BYTES + 1)


def read_raw(path: Path, data: bytes | None = None) -> tuple[dict[str, Any], str]:
    """Return unsanitized (frontmatter, body). Raises SkillFormatError or OSError."""
    data = read_bytes(path) if data is None else data
    if len(data) > MAX_FILE_BYTES:
        raise SkillFormatError("file is larger than 256 KB")
    text = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    match = _FRONTMATTER.match(text)
    if not match:
        raise SkillFormatError("missing YAML frontmatter")
    meta = _yaml_load(match.group(1))
    if not isinstance(meta, dict):
        raise SkillFormatError("frontmatter is not a mapping")
    _check_size(meta)
    return meta, text[match.end() :].strip()


def _strings(meta: dict[str, Any], key: str) -> list[str]:
    value = meta.get(key) or []
    if not isinstance(value, list):
        raise SkillFormatError(f"{key} must be a list")
    return [str(item) for item in value if isinstance(item, (str, int, float))]


def parse_skill(path: Path, data: bytes | None = None) -> Skill:
    """Load one file with every string that can reach the model sanitized."""
    meta, body = read_raw(path, data)
    skill_id = str(meta.get("id") or "")
    if not ID_PATTERN.match(skill_id) or skill_id != path.stem:
        raise SkillFormatError("id must be kebab-case and equal the file name")
    triggers = _strings(meta, "triggers_positive")
    description = str(meta.get("description") or "")
    if not triggers and not description:
        raise SkillFormatError("no triggers_positive and no description")
    rules = meta.get("verification_rules") or []
    if not isinstance(rules, list) or not all(isinstance(rule, dict) for rule in rules):
        raise SkillFormatError("verification_rules must be a list of mappings")
    # Rule messages are shown to Claude by the hooks, so they are cleaned too. Patterns are not text.
    rules = [{**rule, "message": sanitize_line(rule.get("message") or "")} for rule in rules]
    clean, removed = sanitize(body)
    return Skill(
        id=skill_id,
        name=sanitize_line(meta.get("name") or skill_id, 100),
        description=sanitize_line(description, 1000),
        kind=str(meta.get("kind") or "skill"),
        triggers_positive=[sanitize_line(t, 200) for t in triggers[:50]],
        triggers_negative=[sanitize_line(t, 300) for t in _strings(meta, "triggers_negative")[:50]],
        file_signals=[s[:100] for s in _strings(meta, "file_signals")[:50]],
        verification_rules=rules,
        body=clean.strip(),
        path=path,
        removed=removed,
    )


def scan_registry(registry_dir: Path) -> dict[str, tuple[int, int]]:
    """Map file name to (mtime_ns, size) for every skill file. Missing folder means empty."""
    found: dict[str, tuple[int, int]] = {}
    try:
        with os.scandir(registry_dir) as entries:
            for entry in entries:
                if entry.name.endswith(".md") and ID_PATTERN.match(entry.name[:-3]) and entry.is_file(follow_symlinks=False):
                    stat = entry.stat(follow_symlinks=False)
                    found[entry.name] = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        pass
    return found
