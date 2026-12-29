"""Which skills are worth considering for a request: the offline router chooses, so no model has to read all of them."""

from __future__ import annotations

import json
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import paths

# Catch-alls that exist to test the router. They match everything and teach nothing, so nobody is offered one.
GENERIC = frozenset({"api-helper", "code-assistant", "css-helper", "database-helper", "project-helper", "python-helper", "web-helper", "writing-assistant"})


@lru_cache(maxsize=1)
def _records() -> dict[str, str]:
    known = json.loads(Path(__file__).with_name("catalogue.json").read_text(encoding="utf-8"))
    return {s["id"]: s["record"] for s in known}


def about(skill_id: str) -> dict[str, str] | None:
    from router import SkillNotFound, load_skill

    try:
        skill = load_skill(skill_id, paths.registry_dir())
    except (SkillNotFound, OSError, ValueError):
        return None
    return {"id": skill.id, "about": skill.description, "record": _records().get(skill.id, "Not tested yet.")}


def kind(request: str, best: str) -> str:
    """Whether something new is wanted, or a change to what exists. Without a skill that fits, nobody is asked anything fixed."""
    from router.intent import is_build_request

    return "build" if is_build_request(request) else "change" if best != "none" else "other"


def shortlist(request: str) -> dict[str, Any]:
    """{"small": bool, "why", "best": id or "none", "skills": [{id, about, record}]}, best first. Nothing leaves this computer."""
    from router import RouterConfig, route

    config = RouterConfig.from_env()
    with tempfile.TemporaryDirectory(prefix="skillgate-", ignore_cleanup_errors=True) as empty:
        config.reranker, config.log_dir = "off", Path(empty)  # no remote stage, and the request isn't logged
        if config.embeddings != "local":
            config.embeddings = "off"
        got = route(request, empty, registry_dir=paths.registry_dir(), config=config)
    ids = [s for s in dict.fromkeys([*got.selected_skills, *(c["id"] for c in got.candidates)]) if s not in GENERIC]
    skills = [card for s in ids[:5] if (card := about(s))]
    best = next((s for s in got.selected_skills if s not in GENERIC), "none")
    return {"small": got.decided_by in ("small_edit", "prefilter", "empty_prompt"), "why": got.reason, "best": best, "skills": skills}
