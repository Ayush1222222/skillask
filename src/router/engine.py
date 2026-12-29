"""`route()`: run the stages under one deadline and log the decision."""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import RouterConfig
from .index import Index
from .intent import BUILD_SKILL, classify_intent, is_build_request, is_small_edit, may_be_build_request, strip_envelopes
from .models import RouteResult, Skill, SkillNotFound
from .registry import ID_PATTERN, SkillFormatError, parse_skill, scan_registry
from .routelog import append_line
from .scoring import analyze, correct_spelling, decide, rank
from .workspace import Workspace, inspect_workspace

INDEX_BUDGET = 2.0
WORKSPACE_BUDGET = 0.8
EMBEDDING_BUDGET = 1.2
LOG_RESERVE = 0.35
_NAMED = re.compile(r"(?i)\b(?<!not )(?<!n't )(?:use|using|apply|invoke|run|follow|with)\s+(?:the\s+|skill\s+)*[`\"'/]?([a-z0-9]+(?:-[a-z0-9]+)+)(?![\w/]|\.\w)")


def load_registry(registry_dir: str | Path | None = None) -> list[Skill]:
    """Every valid skill, sorted by id. Malformed files are skipped; `skillgate lint` reports them."""
    folder = Path(registry_dir) if registry_dir else RouterConfig.from_env().registry_dir
    skills = []
    for name in sorted(scan_registry(folder)):
        try:
            skills.append(parse_skill(folder / name))
        except (SkillFormatError, OSError):
            continue
    return skills


def load_skill(skill_id: str, registry_dir: str | Path | None = None) -> Skill:
    """One skill with a sanitized body. Raises SkillNotFound (a KeyError) if there is no valid one."""
    if not isinstance(skill_id, str) or not ID_PATTERN.match(skill_id):
        raise SkillNotFound("invalid skill id")  # also blocks path traversal
    config = RouterConfig.from_env()
    folder = Path(os.path.abspath(registry_dir or config.registry_dir))
    path = folder / f"{skill_id}.md"
    try:
        stat = path.stat()
    except OSError:
        raise SkillNotFound(f"no skill named {skill_id}") from None
    skill = _cached_skill(skill_id, folder, config, (stat.st_mtime_ns, stat.st_size))
    if skill:
        return skill
    try:
        return parse_skill(path)
    except (SkillFormatError, OSError) as error:
        raise SkillNotFound(f"skill {skill_id} is unusable: {error}") from None


def _cached_skill(skill_id: str, folder: Path, config: RouterConfig, stamp: tuple[int, int]) -> Skill | None:
    from .index import _connect, cache_file

    path = cache_file(folder, config.cache_dir)
    if not path.exists():
        return None
    index = None
    try:
        index = Index(folder, _connect(str(path)), True)
        return index.get(skill_id) if index.stamp(skill_id) == stamp else None
    except (sqlite3.Error, ValueError, TypeError):
        return None
    finally:
        if index is not None:
            index.close()


def build_index(registry_dir: str | Path | None = None, config: RouterConfig | None = None, seconds: float = 3600.0) -> dict[str, Any]:
    """Build the whole index ahead of time. Needed for registries too large to index inside one route."""
    config = config or RouterConfig.from_env()
    deadline = time.monotonic() + seconds
    index = Index.open(Path(registry_dir or config.registry_dir), config.cache_dir, deadline, full_scan=True)
    try:
        vectors = 0
        if config.embeddings == "local":
            from .local_ir import build_vector_store

            info = build_vector_store(index, Path(registry_dir or config.registry_dir), config.cache_dir)
            vectors = info["skills"]
        elif config.embeddings != "off":
            from .embeddings import ensure_vectors

            vectors = len(ensure_vectors(index, index.rowids(), config, deadline))
        return {"skills": index.count(), "complete": index.complete, "persisted": index.persisted, "vectors": vectors}
    finally:
        index.close()


def route(prompt: str, cwd: str | Path, *, session_id: str | None = None, prompt_id: str | None = None,
          registry_dir: Path | None = None, config: RouterConfig | None = None) -> RouteResult:
    """Choose zero, one or rarely two skills for a prompt. Never raises and stays under 5 seconds."""
    started = time.perf_counter()
    result = RouteResult()
    stages: dict[str, float] = {}
    prompt = prompt if isinstance(prompt, str) else ""
    prompt = prompt.encode("utf-8", "replace").decode("utf-8")
    try:
        config = config or RouterConfig.from_env()
        _route(prompt, cwd, Path(registry_dir or config.registry_dir), config, result, stages)
    except Exception as error:  # noqa: BLE001 - a router bug must not break the user's prompt
        result.selected_skills, result.confidence, result.injected_tokens = [], 0.0, 0
        result.reason = f"router error: {type(error).__name__}"
    result.latency_ms = round((time.perf_counter() - started) * 1000, 2)
    if config is not None:
        try:
            _log(prompt, cwd, session_id, prompt_id, config, result, stages)
        except Exception:  # noqa: BLE001 - logging must not break the user's prompt either
            pass
    return result


def _route(prompt: str, cwd: str | Path, registry_dir: Path, config: RouterConfig, result: RouteResult, stages: dict[str, float]) -> None:
    begin = time.monotonic()
    end = begin + min(config.total_budget, 4.5) - LOG_RESERVE
    mark = time.perf_counter()

    def lap(name: str) -> None:
        nonlocal mark
        now = time.perf_counter()
        stages[name] = round((now - mark) * 1000, 2)
        mark = now

    index = Index.open(registry_dir, config.cache_dir, min(end, begin + INDEX_BUDGET))
    try:
        lap("index")
        total = index.total_tokens()
        result.tokens_saved = total
        if not prompt.strip():
            result.decided_by, result.reason = "empty_prompt", "the prompt is empty"
            return
        prompt = strip_envelopes(prompt)
        if not prompt.strip():
            result.decided_by, result.reason = "prefilter", "only automated text, nothing the user typed"
            return
        intent = classify_intent(prompt)
        if intent.is_system_noise:
            result.decided_by, result.reason = "prefilter", "automated system or background status message ignored"
            return
        query = analyze(prompt)
        note = "" if index.complete else " [index is still being built; run `python -m router.engine --build`]"
        if not index.has_skills():
            result.reason = "the registry has no usable skills" + note
            return

        named = [m.group(1).lower() for m in _NAMED.finditer(prompt[:6000])]
        named = [n for n in dict.fromkeys(named) if index.stamp(n)][:2]
        if not named and is_build_request(prompt) and index.stamp(BUILD_SKILL):
            result.selected_skills, result.confidence = [BUILD_SKILL], 0.95
            result.decided_by, result.reason = "task_kind", "a request to build a new site, page or app" + note
            result.candidates = [{"id": BUILD_SKILL, "score": 0.95}]
            result.injected_tokens = index.body_tokens(result.selected_skills)
            result.tokens_saved = max(0, total - result.injected_tokens)
            return
        if not named and is_small_edit(prompt):
            result.decided_by, result.reason = "small_edit", "one small edit, no skill needed" + note
            return
        if not query.terms and not named:
            result.reason = "the prompt has no content words to match" + note
            return

        # 100% local ONNX 2-stage hybrid IR pipeline (runs inside warm daemon or when configured).
        if config.embeddings == "local" and not named and index.complete:
            from . import local_ir

            if local_ir.is_available():
                store = local_ir.load_vector_store(registry_dir, config.cache_dir, index.digest())
                if store is not None:
                    from .hybrid import route_hybrid

                    workspace = inspect_workspace(cwd, min(end, time.monotonic() + WORKSPACE_BUDGET))
                    result.workspace_signals = workspace.signals()
                    lap("workspace")
                    hr = route_hybrid(
                        prompt,
                        index,
                        store,
                        workspace,
                        intent=intent,
                    )
                    stages.update(hr["stage_ms"])
                    result.candidates = [{"id": c["id"], "score": c["score"]} for c in hr["candidates"][:5]]
                    hr["selected"] = _only_when_building(hr["selected"], prompt)
                    result.selected_skills = hr["selected"]
                    result.confidence = hr["confidence"]
                    result.reason = hr["reason"] + note
                    result.decided_by = hr["decided_by"]
                    if hr["selected"]:
                        result.injected_tokens = index.body_tokens(hr["selected"])
                    result.tokens_saved = max(0, total - result.injected_tokens)
                    return
                note += " [local vectors unavailable; run `python -m router.engine --build`]"

        correct_spelling(query, index)
        lexical = index.search(query.terms)
        lap("retrieve")
        workspace = Workspace()
        if lexical or config.embeddings != "off":
            workspace = inspect_workspace(cwd, min(end, time.monotonic() + WORKSPACE_BUDGET))
        result.workspace_signals = workspace.signals()
        lap("workspace")

        semantic: dict[int, float] = {}
        if config.embeddings not in ("off", "local") and query.specific:
            from .embeddings import similarities
            from .net import NetError

            try:
                semantic = similarities(index, prompt, [row for row, _ in lexical], config, min(end, time.monotonic() + EMBEDDING_BUDGET))
            except NetError as error:
                note += f" [embeddings unavailable: {error}]"
            lap("embeddings")
        ranked = rank(query, index, workspace, semantic, lexical)
        selected, confidence, reason = decide(query, ranked, config.threshold)
        selected = _only_when_building(selected, prompt)
        if named:
            selected, confidence, reason = named, 1.0, "the prompt names the skill"
        top = ranked[:5]
        result.candidates = [{"id": s.id, "score": round(s.score, 4)} for s in top]
        lap("score")

        if config.reranker not in ("off", "local") and not named and any(s.matched for s in top):
            from .net import NetError
            from .rerank import rerank

            cards = [skill for skill in (index.get(s.id) for s in top) if skill]
            seconds = min(config.rerank_timeout, 3.0, end - time.monotonic())
            try:
                selected, confidence, reason = rerank(prompt, result.workspace_signals, cards, config, seconds)
                result.decided_by = "rerank"
            except NetError as error:
                result.decided_by = "rerank_fallback"
                note += f" [reranker unavailable: {error}]"
            lap("rerank")

        result.selected_skills = selected
        result.confidence = round(confidence, 3)
        result.reason = reason + note
        if selected:
            result.injected_tokens = index.body_tokens(selected)
        result.tokens_saved = max(0, total - result.injected_tokens)
    finally:
        index.close()


def _only_when_building(selected: list[str], prompt: str) -> list[str]:
    """Talking about a website is not a request to build one."""
    return selected if may_be_build_request(prompt) else [s for s in selected if s != BUILD_SKILL]


def _log(prompt: str, cwd: Any, session_id: str | None, prompt_id: str | None, config: RouterConfig,
         result: RouteResult, stages: dict[str, float]) -> None:
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "session_id": session_id,
        "prompt_id": prompt_id,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "cwd": str(cwd),
        "latency_ms": result.latency_ms,
        "stage_ms": stages,
        "candidates": result.candidates,
        "winner": result.selected_skills[0] if result.selected_skills else None,
        "selected_skills": result.selected_skills,
        "confidence": result.confidence,
        "reason": result.reason,
        "decided_by": result.decided_by,
        "injected_tokens": result.injected_tokens,
        "tokens_saved": result.tokens_saved,
    }
    if config.log_prompts:
        record["prompt"] = prompt
    append_line(Path(config.log_dir) / "routes.jsonl", record)


def _main() -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(prog="python -m router.engine", description="Build the SkillGate index ahead of time.")
    parser.add_argument("--build", action="store_true", required=True)
    parser.add_argument("--registry", type=Path)
    args = parser.parse_args()
    started = time.perf_counter()
    from .net import NetError

    try:
        summary = build_index(args.registry)
    except NetError as error:
        print(json.dumps({"complete": False, "error": f"embeddings failed: {error}"}))
        return 1
    print(json.dumps({**summary, "seconds": round(time.perf_counter() - started, 2)}))
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(_main())
