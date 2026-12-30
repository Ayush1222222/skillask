"""SkillAsk's library: its own skills, and a list of openly licensed ones from other people's collections.

library.json holds a name, a short description, a link and the licence of each. It is made by app/library.py.
The text of somebody else's skill is not in SkillAsk. It is read from GitHub, from one exact version, when a person picks it.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import github_skills, paths

OWN = "SkillAsk"


@lru_cache(maxsize=1)
def _others() -> list[dict[str, Any]]:
    listed = json.loads(Path(__file__).with_name("library.json").read_text(encoding="utf-8"))
    return [{"id": f"{s['repo'].split('/')[0]}/{s['name']}", "name": s["name"], "about": s["about"], "repo": s["repo"], "stars": s["stars"], "licence": s["licence"],
             "url": f"https://github.com/{s['repo']}/blob/{s['commit']}/{quote(s['path'])}",
             "raw": f"{github_skills.RAW}/{s['repo']}/{s['commit']}/{quote(s['path'])}", "record": ""} for s in listed]


@lru_cache(maxsize=1)
def _own() -> list[dict[str, Any]]:
    from router import load_registry

    from .shortlist import GENERIC, about

    cards = [about(s.id) for s in load_registry(paths.registry_dir()) if s.id not in GENERIC]
    return [{"id": c["id"], "name": c["id"], "about": c["about"], "repo": OWN, "stars": 0, "licence": "MIT", "url": "", "raw": "", "record": c["record"]} for c in cards if c]


# The first topic whose words the name or description holds most often. Only for browsing; the search doesn't use it.
TOPICS = {
    "Websites and design": "website web page landing frontend design css ui ux react next vue svelte angular tailwind accessibility animation theme component canvas",
    "Mobile apps": "mobile ios android swift swiftui flutter kotlin expo native",
    "Servers and APIs": "api rest graphql backend server fastapi django flask rails laravel spring nestjs node websocket microservice grpc express",
    "Data and databases": "sql database postgres data pipeline analytics dashboard spark dbt etl schema warehouse migration kpi pandas csv snowflake",
    "AI and language models": "llm ai rag prompt embedding ml model machine learning vector fine-tuning mlops langchain computer-vision",
    "Tests and bugs": "test testing tdd debug debugging bug qa e2e playwright review error refactor coverage",
    "Security": "security threat vulnerability pentest incident-response compliance gdpr soc auth secret secrets red-team pci stride",
    "Running and deploying": "deploy deployment docker kubernetes ci cd pipeline terraform aws azure gcp cloud monitoring observability helm devops sre cost release grafana gitlab",
    "Documents and text": "documentation docs pdf docx pptx xlsx slides writing readme document markdown changelog report",
    "Marketing and business": "marketing seo sales pricing copywriting email ads cro content launch business customer brand revenue social referral churn startup finance legal hr",
    "Games and devices": "game unity godot unreal embedded iot firmware arduino hardware",
}


@lru_cache(maxsize=1)
def every() -> list[dict[str, Any]]:
    import re

    sets = {name: set(words.split()) for name, words in TOPICS.items()}

    def topic(s: dict[str, Any]) -> str:
        name, about = re.findall(r"[a-z]+", s["name"].lower()), re.findall(r"[a-z]+", s["about"].lower())
        points = {t: 3 * sum(w in words for w in name) + sum(w in words for w in set(about)) for t, words in sets.items()}
        best = max(points, key=lambda t: points[t])
        return best if points[best] else "Other"

    return [s | {"topic": topic(s)} for s in _own() + _others()]


@lru_cache(maxsize=1)
def _index() -> tuple[list[tuple[Counter[str], int]], dict[str, float]]:
    from router.text import stem, tokenize

    cards, seen = [], Counter()
    for s in every():
        words = Counter(tokenize(s["about"]))
        for w in {stem(p) for p in s["name"].lower().replace("_", "-").split("-")}:
            words[w] += 3
        cards.append((words, sum(words.values())))
        seen.update(set(words))
    return cards, {w: math.log(1 + (len(cards) - n + 0.5) / (n + 0.5)) for w, n in seen.items()}


def search(request: str, more: list[str] | None = None, most: int = 8) -> list[dict[str, Any]]:
    """The skills that match best. `more` holds other words for the same job: what a model understood, or the question skill's."""
    from router.text import tokenize

    want: Counter[str] = Counter()
    for text, weight in [(request, 1.0)] + [(m, 0.5) for m in more or []]:
        for word in set(tokenize(text)):
            want[word] = max(want[word], weight) + (0.2 if want[word] else 0)
    cards, rare = _index()
    average = sum(size for _, size in cards) / len(cards)
    ranked = []
    for skill, (words, size) in zip(every(), cards, strict=True):
        score = sum(weight * rare[w] * words[w] * 2.2 / (words[w] + 1.2 * (0.4 + 0.6 * size / average)) for w, weight in want.items() if w in words)
        if score > 0:
            ranked.append((score * (1.15 if skill["repo"] == OWN else 1.0), skill))
    ranked.sort(key=lambda r: -r[0])
    return [s | {"score": round(score, 2)} for score, s in ranked[:most]]


def find(skill_id: str) -> dict[str, Any] | None:
    return next((s for s in every() if s["id"] == skill_id), None)
