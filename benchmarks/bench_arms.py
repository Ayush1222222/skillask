"""Workspace setup for both arms, and the registry reader the benchmark uses."""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

from bench_tasks import Task

EXPECTED_SKILL_COUNT = 30


def est_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


@dataclass(frozen=True)
class RegistrySkill:
    id: str
    kind: str
    description: str
    triggers_positive: tuple[str, ...]
    triggers_negative: tuple[str, ...]
    rules: tuple[dict, ...]
    body: str

    def listing(self) -> str:
        """The baseline description: the registry's own text plus its positive and negative triggers."""
        parts = [self.description.strip()]
        if self.triggers_positive:
            parts.append("Use for: " + "; ".join(t.strip() for t in self.triggers_positive) + ".")
        parts += [t.strip().rstrip(".") + "." for t in self.triggers_negative]
        return " ".join(" ".join(parts).split())

    def skill_md(self) -> str:
        front = yaml.safe_dump({"name": self.id, "description": self.listing()},
                               allow_unicode=True, sort_keys=False, width=10**6)
        return f"---\n{front}---\n\n{self.body.strip()}\n"


def read_registry(directory: Path) -> list[RegistrySkill]:
    skills = []
    for path in sorted(directory.glob("*.md")):
        match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z", path.read_text(encoding="utf-8"), re.S)
        if not match:
            raise ValueError(f"{path.name}: no YAML frontmatter")
        meta = yaml.safe_load(match.group(1))
        skills.append(RegistrySkill(
            id=meta["id"], kind=meta.get("kind", "skill"), description=meta["description"],
            triggers_positive=tuple(meta.get("triggers_positive") or ()),
            triggers_negative=tuple(meta.get("triggers_negative") or ()),
            rules=tuple(meta.get("verification_rules") or ()), body=match.group(2)))
    return skills


def registry_digest(directory: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.glob("*.md")):
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:16]


def registry_tokens(skills: list[RegistrySkill]) -> dict:
    return {
        "listing_tokens_est": sum(est_tokens(f"- {s.id}: {s.listing()}\n") for s in skills),
        "all_bodies_tokens_est": sum(est_tokens(s.body) for s in skills),
    }


def seed_workspace(ws: Path, task: Task) -> None:
    ws.mkdir(parents=True, exist_ok=True)
    for name, content in task.seeds.items():
        path = ws / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    # A git root stops project-config discovery from walking up into the user's home directory.
    git = shutil.which("git")
    if git:
        subprocess.run([git, "init", "-q"], cwd=ws, capture_output=True, timeout=30, check=False)


def install_arm_a(ws: Path, skills: list[RegistrySkill]) -> None:
    for skill in skills:
        path = ws / ".claude" / "skills" / skill.id / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(skill.skill_md(), encoding="utf-8", newline="\n")


def install_arm_b(ws: Path, env: dict[str, str], python: str = sys.executable, extra: tuple[str, ...] = ()) -> None:
    run = subprocess.run([python, "-m", "skillgate.cli", "install", "--project", str(ws), *extra],
                         env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=60, check=False)
    if run.returncode != 0:
        raise RuntimeError(f"skillgate install failed ({run.returncode}): {(run.stderr or run.stdout)[-400:]}")
    if not hook_commands(ws, "UserPromptSubmit"):
        raise RuntimeError("skillgate install left no UserPromptSubmit hook in .claude/settings.json")


def hook_commands(ws: Path, event: str) -> list[dict]:
    """Hook entries from the project settings file, the only one --setting-sources project reads."""
    path = ws / ".claude" / "settings.json"
    if not path.exists():
        return []
    groups = (json.loads(path.read_text(encoding="utf-8")).get("hooks") or {}).get(event) or []
    return [h for g in groups for h in g.get("hooks") or [] if h.get("command")]


def leaking_instructions(ws: Path) -> list[Path]:
    """CLAUDE.md files in parent directories would reach both arms and change what is measured."""
    return [p for parent in ws.resolve().parents
            for p in (parent / "CLAUDE.md", parent / "CLAUDE.local.md") if p.exists()]
