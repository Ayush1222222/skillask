"""Turn one finished run into a record: status, activation, violations and tokens."""
from __future__ import annotations

import ast
import fnmatch
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Callable

from bench_arms import RegistrySkill, est_tokens
from bench_proc import ALLOWED_TOOLS, ProcResult
from bench_stream import Stream, usage_of
from bench_tasks import Task

_IGNORED_DIRS = {".claude", ".git", ".skillgate", "node_modules", "__pycache__"}


def snapshot(ws: Path) -> dict[str, str]:
    files = {}
    for root, dirs, names in os.walk(ws):
        dirs[:] = [d for d in dirs if d not in _IGNORED_DIRS]
        for name in names:
            path = Path(root) / name
            files[path.relative_to(ws).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def changed_files(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(p for p, digest in after.items() if before.get(p) != digest)


def _redact(text: str) -> str:
    home = str(Path.home())
    return text.replace(home, "~").replace(home.replace("\\", "/"), "~").replace(home.replace("\\", "\\\\"), "~")


# ---------- status ----------

def classify(arm: str, proc: ProcResult, stream: Stream, skill_ids: set[str],
             routes: list[dict]) -> tuple[str, str]:
    """ok | timeout | budget | error | invalid. Only `ok` runs are scored.

    `invalid` means the arm was not the arm we meant to test, whatever the model then did.
    """
    if stream.init:
        extra = sorted(set(stream.tools) - set(ALLOWED_TOOLS))
        if extra:
            return "invalid", f"unexpected tools exposed: {', '.join(extra)}"
        if "Skill" not in stream.tools:
            return "invalid", "Skill tool missing"
        listed = skill_ids & set(stream.listed_skills)
        if arm == "A" and listed != skill_ids:
            return "invalid", f"only {len(listed)} of {len(skill_ids)} registry skills listed"
        if arm == "B" and listed:
            return "invalid", f"{len(listed)} registry skills leaked into arm B"
        if arm == "A" and stream.hooks_seen():
            return "invalid", "hooks ran in arm A"
    if proc.timed_out:
        return "timeout", "killed at the deadline"
    if not stream.result:
        return "error", f"no result event (exit {proc.returncode})"
    subtype = str(stream.result.get("subtype") or "")
    if "budget" in subtype:
        return "budget", subtype
    if stream.result.get("is_error") or subtype != "success":
        return "error", _redact(f"{subtype}: {str(stream.result.get('result') or '')[:300]}")
    if not stream.init:
        return "error", "no init event"
    if arm == "B" and "UserPromptSubmit" not in stream.hooks_seen():
        return "invalid", "no UserPromptSubmit hook event in arm B"
    # The hooks fail open. Without this, a crashed router would look like a correct "no skill" decision.
    if arm == "B" and not routes:
        return "error", "the SkillGate hook ran but logged no routing decision"
    return "ok", ""


def hook_failures(stream: Stream, log_dir: Path) -> int:
    """SkillGate hooks that failed open (its own error log) or exited with an unexpected code."""
    path = log_dir / "hook_errors.log"
    logged = 0
    if path.exists():
        logged = len(re.findall(r"^\S+ \[\w+\] ", path.read_text(encoding="utf-8", errors="replace"), re.M))
    bad_exit = sum(e.get("exit_code") not in (None, 0, 2) for e in stream.hook_events)
    return logged + bad_exit


# ---------- activation ----------

def read_routes(log_dir: Path, session_id: str) -> list[dict]:
    path = log_dir / "routes.jsonl"
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("session_id") == session_id:
                rows.append(row)
    return rows


def _names_skill(context: str, skill: RegistrySkill) -> bool:
    """The injected text must carry this skill's body, not merely mention its id."""
    lines = [ln.strip() for ln in skill.body.splitlines() if len(ln.strip()) >= 30]
    return skill.id in context and any(ln in context for ln in lines[:12])


def activation(arm: str, task: Task, stream: Stream, routes: list[dict],
               skills: dict[str, RegistrySkill]) -> dict:
    record: dict = {"builtin_skills": [], "failed_skill_calls": []}
    if arm == "A":
        calls = stream.skill_calls()
        active = [c["skill"] for c in calls if c["ok"] and c["skill"] in skills]
        record["builtin_skills"] = sorted({c["skill"] for c in calls if c["ok"] and c["skill"] not in skills})
        record["failed_skill_calls"] = [c["skill"] for c in calls if not c["ok"]]
    else:
        contexts = stream.injected_contexts()
        selected = [s for row in routes for s in row.get("selected_skills") or []]
        active = [s for s in selected if s in skills and any(_names_skill(c, skills[s]) for c in contexts)]
        record["builtin_skills"] = sorted({c["skill"] for c in stream.skill_calls() if c["ok"]})
        record["routed"] = list(dict.fromkeys(selected))
        record["selected_not_injected"] = sorted(set(selected) - set(active))
        record["injected_without_route"] = bool(contexts) and not selected
        record["route"] = [{k: r.get(k) for k in ("confidence", "decided_by", "latency_ms", "candidates", "reason")}
                           for r in routes]
    record["skills"] = list(dict.fromkeys(active))
    record["correct"] = task.expected_skill in record["skills"] if task.positive else not record["skills"]
    record["wrong_skills"] = [s for s in record["skills"] if s != task.expected_skill]
    return record


# ---------- violations ----------

def _applies(rule: dict, rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(name.lower(), str(g).lower()) for g in rule.get("files") or ["*"])


def _count(violations) -> dict[str, int]:
    errors = sum(v.severity == "error" for v in violations)
    return {"errors": errors, "warnings": len(violations) - errors}


def _parses(source: str) -> bool:
    try:
        ast.parse(source)
    except (SyntaxError, ValueError):
        return False
    return True


def violations(task: Task, ws: Path, changed: list[str], skills: dict[str, RegistrySkill],
               check_file: Callable) -> dict:
    """Score every created or changed file against the expected skill's rules.

    States: scored, not_covered (files exist but no rule applies to them), no_output, not_applicable.
    """
    if not task.positive:
        return {"state": "not_applicable"}
    if not changed:
        return {"state": "no_output", "files": 0}
    rules = list(skills[task.expected_skill].rules)
    found, broken, seed_errors, lines, covered = [], [], 0, 0, 0
    for rel in changed:
        applicable = [r for r in rules if _applies(r, rel)]
        if not applicable:
            continue
        covered += 1
        text = (ws / rel).read_text(encoding="utf-8", errors="replace")
        lines += len(text.splitlines())
        if rel.endswith(".py") and not _parses(text):
            broken.append(rel)  # AST rules cannot see into it, so its low count means nothing
        found += [(rel, v) for v in check_file(str(ws / rel), rules, content=text)]
        if rel in task.seeds:
            seeded = check_file(str(ws / rel), rules, content=task.seeds[rel])
            seed_errors += _count(seeded)["errors"]
    record = {"files": len(changed), "files_covered": covered}
    if not covered:
        return {"state": "not_covered", **record}
    return {
        "state": "scored", **record, "lines": lines, **_count([v for _, v in found]),
        "seed_errors": seed_errors, "syntax_errors": broken,
        "items": [{"file": rel, "line": v.line, "rule": v.rule_id, "severity": v.severity} for rel, v in found],
    }


# ---------- tokens ----------

def skill_overhead(arm: str, active: dict, stream: Stream, skills: dict[str, RegistrySkill],
                   listing_tokens: int) -> dict:
    if arm == "A":
        bodies = sum(est_tokens(skills[s].body) for s in active["skills"])
        return {"listing_est": listing_tokens, "loaded_est": bodies, "feedback_est": 0,
                "total_est": listing_tokens + bodies}
    injected = sum(est_tokens(c) for c in stream.injected_contexts())
    feedback = sum(est_tokens(c) for c in stream.contexts("PostToolUse") + stream.hook_feedback)
    return {"listing_est": 0, "loaded_est": injected, "feedback_est": feedback, "total_est": injected + feedback}


# ---------- whole record ----------

def score_run(*, arm: str, task: Task, proc: ProcResult, stream: Stream, ws: Path, before: dict[str, str],
              log_dir: Path, skills: dict[str, RegistrySkill], listing_tokens: int,
              check_file: Callable, save_to: Path) -> dict:
    session = str((stream.init or {}).get("session_id") or "")
    routes = read_routes(log_dir, session)
    status, detail = classify(arm, proc, stream, set(skills), routes)
    changed = changed_files(before, snapshot(ws))
    for rel in changed:
        target = save_to / "files" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ws / rel, target)
    active = activation(arm, task, stream, routes, skills)
    root = ws.resolve()
    outside = [p for p in stream.written_paths()
               if not (Path(p) if Path(p).is_absolute() else root / p).resolve().is_relative_to(root)]
    return {
        "status": status, "status_detail": detail, "wall_ms": round(proc.wall_ms),
        "model": (stream.init or {}).get("model"), "tools": stream.tools,
        "listed_registry_skills": len(set(skills) & set(stream.listed_skills)),
        "activation": active,
        "violations": violations(task, ws, changed, skills, check_file) if status == "ok" else {"state": "excluded"},
        "changed_files": changed, "writes_outside_workspace": len(outside),
        "usage": usage_of(stream),
        "skill_overhead": skill_overhead(arm, active, stream, skills, listing_tokens),
        "stop_blocks": len(stream.hook_feedback), "hook_failures": hook_failures(stream, log_dir),
        "permission_denials": [d.get("tool_name") for d in (stream.result or {}).get("permission_denials") or []],
        "answer": _redact(str((stream.result or {}).get("result") or "")[:300]),
    }
