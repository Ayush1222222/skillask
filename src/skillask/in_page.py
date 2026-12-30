"""What the app's window may call (see web.py). Everything here takes and returns plain data.

Qwen decides. mind.py says what to ask it next and what its answers mean.
"""

from __future__ import annotations

from typing import Any

from . import brain, decide, gate, github_skills, library, mind
from .shortlist import shortlist

START = ("The answers above are mine. Don't interview me again. If something small is still open, choose what fits them best, "
         "write your choices down in one short list, and start.")
_found: dict[str, dict[str, Any]] = {}

begin, heard, answered, enough, construct = mind.begin, mind.heard, mind.answered, mind.enough, mind.construct
without_a_model = decide.without_a_model


def small(request: str) -> bool:
    """True for a small edit that is fully described. Found by code, so that no model has to start for it."""
    return shortlist(request)["small"]


def _card(s: dict[str, Any]) -> dict[str, Any]:
    return {k: s[k] for k in ("id", "name", "about", "repo", "url", "stars", "licence", "record", "raw", "topic")}


def look(request: str, understood: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The skills that could fit, best first, from the whole library."""
    u = understood or {"thing": "", "search": [], "hints": decide.hints(request)}
    more = [u["thing"], *u["search"], decide.guide()[u["hints"]]["find"] if u["hints"] else ""]
    return [_card(s) for s in library.search(request, [m for m in more if m])]


def shelves() -> list[dict[str, Any]]:
    """The whole library, for browsing."""
    return [_card(s) for s in library.every()]


def words(request: str, understood: dict[str, Any] | None = None) -> list[str]:
    """Words for a GitHub search. The person sees and changes them before anything is sent."""
    hint = understood["hints"] if understood else decide.hints(request)
    from_guide = decide.guide()[hint]["find"].split()[:3] if hint else []
    return (from_guide or github_skills.clean_words(((understood or {}).get("search") or [request])[0].split()))[:3]


def read_skill(skill_id: str, text: str) -> dict[str, Any]:
    """Cleans the text that the page fetched for a skill from somebody else's collection."""
    card = library.find(skill_id)
    got = github_skills._read_skill(text) if card and card["raw"] else None
    if not got or not got[2]:
        return {"problem": "its text could not be read"}
    _found[skill_id] = card | {"text": got[2]}
    return {"text": got[2]}


class _Missing(Exception):
    """The page has to fetch these addresses first. Python can't open a connection in a browser."""


def search(wanted: str, pages: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """{"need": [addresses]} until the page has fetched them all, then {"found": [...]} or {"problem": why}."""
    def get(urls: list[str]) -> dict[str, dict[str, Any]]:
        if missing := [u for u in urls if u not in pages]:
            raise _Missing(missing)
        return {u: pages[u] for u in urls}

    try:
        found = github_skills.find(wanted, get=get)
    except _Missing as error:
        need = error.args[0]
        return {"need": need} if all(github_skills._allowed(u) for u in need) else {"problem": "refused to open an address"}
    except github_skills.SearchError as error:
        return {"problem": str(error)}
    return {"found": keep(found)}


def keep(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remembers skills from a GitHub search for `message`, and gives the cards to show."""
    _found.update({s["url"]: s for s in found})
    return [{k: s[k] for k in ("name", "about", "repo", "url", "stars", "licence")} | {"id": s["url"], "raw": "", "record": "", "topic": ""} for s in found]


def message(request: str, answers: list[dict[str, str]], skill: str = "", built: dict[str, Any] | None = None) -> str:
    """Everything for the coding agent in one text. `skill` is an id from the library, an address from `search`, or empty.
    `built` is a skill that was written for this request: {"name", "text"}."""
    said = any(a["answer"] != brain.YOU_DECIDE for a in answers)
    parts = [brain.for_claude(request, answers)] + ([START] if said else [])
    if skill or built:
        if built:
            name, source, text = built["name"], "written for this request from my answers, not tested", built["text"]
            note = "A small model wrote it, so use your own judgement where it is wrong. What I wrote above wins."
        elif skill in _found:
            got = _found[skill]
            name, source, text = got["name"], f"{got['url']}, licence: {got['licence']}", got["text"]
            note = gate.WARNING.replace("the person asked for", "I asked for").replace("the person wants", "I want")
        else:
            own = gate.Gate._own(skill)
            name, source, text, note = own["id"], gate.OWN, own["text"], "Follow it where it fits my request. What I wrote above wins."
        cut = f"\n[Only the first {gate.MAX_SKILL} characters.]" if len(text) > gate.MAX_SKILL else ""
        ask = " If it tells you to question me first, use my answers above instead." if said else ""
        parts.append(f"Use the skill below. {note}{ask}\n\n===== Skill: {name} ({source}) =====\n\n{text[:gate.MAX_SKILL].strip()}{cut}\n\n===== End of the skill =====")
    return "\n\n".join(parts)
