"""SkillAsk inside a web page. The website runs this same package in the visitor's browser with Pyodide, so there is no
server and nothing to install. Everything here takes and returns plain data. See site/build/engine.py and finder.js.
"""

from __future__ import annotations

import re
from typing import Any

from . import brain, gate, github_skills
from .shortlist import shortlist

MORE = ("Before you start, ask me one to three questions about what is still open and would change the result. "
        "Make them about this request, and don't ask what I already answered.")
_found: dict[str, dict[str, Any]] = {}


class _Missing(Exception):
    """The page has to fetch these addresses first. Python can't open a connection in a browser."""


def _words(request: str) -> list[str]:
    """A first guess at search words. The person sees and changes them before anything is sent."""
    from router.text import GENERIC, tokenize

    telling = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9+#-]{2,}", request) if (stems := tokenize(w)) and not set(stems) & GENERIC]
    return github_skills.clean_words(telling)[:3]


def look(request: str) -> dict[str, Any]:
    """The skills of SkillAsk's own library that could fit, best first."""
    return shortlist(request) | {"words": _words(request)}


def search(words: str, pages: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """{"need": [addresses]} until the page has fetched them all, then {"found": [...]} or {"problem": why}."""
    def get(urls: list[str]) -> dict[str, dict[str, Any]]:
        if missing := [u for u in urls if u not in pages]:
            raise _Missing(missing)
        return {u: pages[u] for u in urls}

    try:
        found = github_skills.find(words, get=get)
    except _Missing as error:
        need = error.args[0]
        return {"need": need} if all(github_skills._allowed(u) for u in need) else {"problem": "refused to open an address"}
    except github_skills.SearchError as error:
        return {"problem": str(error)}
    _found.update({s["url"]: s for s in found})
    return {"found": [{k: s[k] for k in ("name", "about", "repo", "url", "stars", "licence")} for s in found]}


def message(request: str, answers: list[dict[str, str]], skill: str = "", ask_more: bool = True) -> str:
    """Everything for the coding agent in one text. `skill` is an id from `look`, an address from `search`, or empty."""
    parts = [brain.for_claude(request, answers)]
    if ask_more:
        parts.append(MORE)
    if skill:
        if skill in _found:
            got = _found[skill]
            name, source = got["name"], f"{got['url']}, licence: {got['licence']}"
            text, note = got["text"], gate.WARNING.replace("the person asked for", "I asked for").replace("the person wants", "I want")
        else:
            got = gate.Gate._own(skill)
            name, source, text, note = got["id"], gate.OWN, got["text"], "Follow it where it fits my request. What I wrote above wins."
        cut = f"\n[Only the first {gate.MAX_SKILL} characters.]" if len(text) > gate.MAX_SKILL else ""
        parts.append(f"Use the skill below. {note}\n\n===== Skill: {name} ({source}) =====\n\n{text[:gate.MAX_SKILL].strip()}{cut}\n\n===== End of the skill =====")
    return "\n\n".join(parts)
