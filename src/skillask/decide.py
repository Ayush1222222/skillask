"""What the deciding model is asked, and how its answers are read. mind.py holds the order of the steps.

There is no list of kinds of jobs that a request has to fit. The model says in its own words what is wanted and which
decisions are still open. question_skill.md only adds hints when it clearly fits.

This file never calls a model, so the same prompts work with Qwen in a browser and with any model on a computer. The
questions are one growing conversation, so a model reads its rules only once.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import brain

KINDS = ("new", "change", "tiny")
_S = {"type": "string"}


@lru_cache(maxsize=1)
def guide() -> dict[str, dict[str, Any]]:
    """The question skill, {job: {about, find, points: [{question, options}]}}."""
    jobs: dict[str, dict[str, Any]] = {}
    for part in Path(__file__).with_name("question_skill.md").read_text(encoding="utf-8").split("\n## ")[1:]:
        name, _, rest = part.partition("\n")
        job: dict[str, Any] = {"about": "", "find": "", "points": []}
        for line in rest.splitlines():
            if line.startswith("- "):
                question, *options = [p.strip() for p in line[2:].split(" | ")]
                job["points"].append({"question": question, "options": options})
            elif ": " in line:
                key, _, value = line.partition(": ")
                job[key] = value.strip()
        jobs[name.strip()] = job
    return jobs


def hints(text: str) -> str:
    """The part of the question skill that clearly fits, or "". A weak match would push a request into a wrong drawer."""
    from router.text import tokenize

    words, best = set(tokenize(text)), ("", 0.99)
    for name, job in guide().items():
        parts = [set(tokenize(part)) for part in job["about"].split(",")]
        score = sum(1.0 for part in parts if part and part <= words)
        if name != "other" and score > best[1]:
            best = (name, score)
    return best[0]


def _call(system: str, user: str, schema: dict[str, Any], most: int) -> dict[str, Any]:
    return {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "schema": schema, "max_tokens": most}


def _object(**fields: Any) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


_RULES = """You help a person who asks a coding agent for something in a few words. Before the agent starts, you find out what they left open. They know their own situation well and nothing about technology. Every reply is JSON.

First you read the request:
- size: "new" to make something, "change" for something that exists, "tiny" only for a small edit that is fully described.
- language: the language they write in. Short or technical requests are English.
- thing: what will exist at the end, in one sentence, as a developer would say it. Add nothing they didn't say.
- decisions: five things that only this person can decide and that change what gets built, the most important first. Write each as a full question of its own that names the people and things of THIS request. Sides to look at, the first one always and the others where they matter: the meaning of the key word of the request; an unnamed rule, number or limit; two things that clash; something missing, late or broken off halfway; the source of the information; the people with access to it. They are about using the finished thing on an ordinary or a bad day, never about the project around it, such as approval, launch, hosting, staff or cost. In "said", copy the exact words of the request that already settle it, or leave it empty.
- search: three phrases for the know-how this needs, as a developer would search for them, in English.

Then you ask one question at a time. A question is under 20 words, about one decision, in words from the person's own life. Its 3 answers are short, really different, and each could be right. Never ask how to build or measure something, about programming, tools, parts to buy, budget, deadlines, approval, launch or "features", and never what they have already said.

Three examples of a good question:
- "translate our menu": Should dishes keep their own names? / Yes, with a short explanation / No, translate everything / Only the famous ones
- "alarm for the freezer": How warm may it get before it wakes you? / One degree above normal / Only when food is in danger / Any change
- "rank our chess club": Does a win against a strong player count more? / Yes / No, every win is equal / Only in finals"""

_ONE = _object(opened=_S, question=_S, options={"type": "array", "items": _S, "minItems": 3, "maxItems": 3})


def understand(request: str) -> dict[str, Any]:
    three = {"type": "array", "items": _S, "minItems": 3, "maxItems": 3}
    decisions = {"type": "array", "items": _object(decision=_S, said=_S), "minItems": 5, "maxItems": 5}
    return _call(_RULES, f'The request: "{request}"\n\nRead it.', _object(size={"enum": list(KINDS)}, language=_S, thing=_S, decisions=decisions, search=three), 420)


def read_understand(text: str, request: str) -> dict[str, Any]:
    from .must_ask import said

    got = _json(text)
    language, thing = brain._line(got.get("language"), 30), brain._line(got.get("thing"), 300) or brain._line(request, 300)
    decisions: list[dict[str, Any]] = []
    for d in _list(got.get("decisions")):
        what = brain._line(d.get("decision"), 200) if isinstance(d, dict) else ""
        tech = _TECH.search(what)
        if what and not (tech and tech[0].lower() not in request.lower()) and not _runs(what, 6) & _runs(_RULES, 6) and not any(_same(what, k["what"], request) for k in decisions):
            quote = brain._line(d.get("said"), 200)
            decisions.append({"what": what, "said": len(quote.split()) > 1 and said(request, quote) and quote.lower() != request.strip().lower()})
    size = got.get("size") if got.get("size") in KINDS else "new"
    if size == "tiny" and not _tiny(request):
        size = "change"  # a small model calls short requests small jobs, and then nobody would be asked anything
    return {"size": size, "language": language if language.isalpha() else "English", "thing": thing, "decisions": decisions[:5],
            "search": [line for s in _list(got.get("search")) if isinstance(s, str) and (line := brain._line(s, 60))][:3], "hints": hints(request), "raw": text}


def _tiny(request: str) -> bool:
    from .shortlist import shortlist

    return bool(shortlist(request)["small"])


def ask(request: str, understood: dict[str, Any], asked: list[dict[str, Any]], about: str, refused: str = "") -> dict[str, Any]:
    """The call for the next question. `about` is the open decision whose turn it is."""
    call, end = understand(request), f"Write in {understood['language']}."
    talk = [*call["messages"], {"role": "assistant", "content": understood["raw"]}]
    first = ""
    if understood["hints"]:
        first = "Things that often go wrong with this when nobody asks:\n" + "\n".join(f"- {p['question']}" for p in guide()[understood["hints"]]["points"]) + "\n"
    turn = first + "Ask the first question."
    for one in asked:
        talk += [{"role": "user", "content": f"{turn} Decision: {one['about']}\n{end}"}, {"role": "assistant", "content": one["raw"]}]
        turn = (f"The answer: {one['answer']}\nDoes this answer open a new decision that nobody thought of and that must be known? Then name it in \"opened\" and ask about it. "
                "Usually it doesn't: then leave \"opened\" empty and ask the next question.")
    refusal = f"\nNot this one again: {refused}" if refused else ""
    talk.append({"role": "user", "content": f"{turn} Decision: {about}\n{end}{refusal}"})
    return call | {"messages": talk, "schema": _ONE, "max_tokens": 220}


_TECH = re.compile(r"\b(?:programming language|framework|database|backend|frontend|api|library|server|tech stack|budget|deadline|features?|cloud|hosted|hosting|sign(?:s|ed)? off|approves? the (?:final |finished )?(?:design|look|site|website)|before (?:we |it )?(?:go(?:es)? live|launch)|python|javascript|react)\b", re.I)


def read_question(text: str, request: str, asked: list[dict[str, Any]]) -> dict[str, Any]:
    """{"question", "options", "opened", "raw"}, or {"refused": the bad question, "why"}."""
    got = _json(text)
    question = brain._line(got.get("question"), 240)
    options = list(dict.fromkeys(line for o in _list(got.get("options")) if isinstance(o, str) and (line := brain._line(o, 120))))[:4]
    first, mark, rest = question.partition("?")
    if mark and any(o.lower().strip(" .!?") in rest.lower() for o in options):
        question = first + mark  # a small model sometimes writes its answers behind the question too
    why = ""
    if not question or len(options) < 2:
        why = "not a question with answers"
    elif _runs(question) & _runs(_RULES):
        why = "copied from the examples"
    elif (tech := _TECH.search(question)) and tech[0].lower() not in request.lower():
        why = "about technology"
    elif any(_same(question, a["question"], request) for a in asked):
        why = "asked before"
    elif len({o.lower().strip(" .!") for o in options}) < len(options):
        why = "the answers are the same"
    return {"refused": question, "why": why} if why else {"question": question, "options": options, "opened": brain._line(got.get("opened"), 200), "raw": text}


def _runs(text: str, size: int = 5) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[n:n + size]) for n in range(len(words) - size + 1)}


def _same(one: str, two: str, request: str) -> bool:
    """The same question in other words. Words of the request are in every question, so they don't count."""
    known = _words(request)
    a, b = _words(one) - known, _words(two) - known
    return len(a & b) >= 0.75 * min(len(a), len(b)) if a and b else _words(one) == _words(two)


def without_a_model(request: str) -> dict[str, Any]:
    """Ready questions from the question skill, for a computer that can't run the model."""
    hint = hints(request)
    points = guide()[hint or "other"]["points"][:4]
    return {"hint": hint, "questions": [{"question": p["question"], "options": p["options"]} for p in points]}


FITS = {"made for this job": 1.0, "covers the main part": 0.7, "only related": 0.3, "none": 0.0}


def _facts(request: str, understood: dict[str, Any], asked: list[dict[str, Any]]) -> str:
    said = "\n".join(f"- {a['question']} {a['answer']}" for a in asked)
    return f"The request: {request}\nWhat will exist: {understood['thing']}" + (f"\nWhat the person decided:\n{said}" if said else "")


def choose(request: str, understood: dict[str, Any], asked: list[dict[str, Any]], skills: list[dict[str, Any]]) -> dict[str, Any]:
    listed = "\n".join(f"{n}. {s['name']}: {s['about'][:200]}" for n, s in enumerate(skills, 1))
    return _call(
        "You look for the skill that a coding agent should read before it does a job. A skill is a page of know-how. Be strict: a skill that is about something else wastes the agent's attention.\n"
        "It must be about the work itself, not only share a word with it. One for another language, platform or product is wrong, and so is a general one, such as on databases or design, for a job that is mainly about something else.\n"
        "Answer as JSON. job: what will exist when the job is done, in at most five words. "
        "pick: the number of the skill whose result is closest to that whole thing. One that makes the whole thing beats one that only makes a part of it, such as its payments or its emails. Pick one even if all are far off. teaches: what a person makes when they follow that skill, in at most five words. "
        "same: true only when job and teaches are the same kind of thing. A register of members and a series of emails are not the same, even if the register sends emails. "
        "need: in a few words, the know-how this job needs most. why: one short sentence on what that skill covers of the job, and what it misses. fit: \"made for this job\", \"covers the main part\", \"only related\" when it helps with one side of the job, or \"none\".",
        f"{_facts(request, understood, asked)}\n\nThe skills:\n{listed}",
        _object(job=_S, pick={"type": "integer", "minimum": 1, "maximum": max(1, len(skills))}, teaches=_S, same={"type": "boolean"}, need=_S, why=_S, fit={"enum": list(FITS)}), 220)


def read_choose(text: str, skills: list[dict[str, Any]]) -> dict[str, Any]:
    got = _json(text)
    pick, fit = got.get("pick"), FITS.get(str(got.get("fit")).strip().lower(), 0.0)
    if isinstance(pick, str) and pick.strip().isdecimal():
        pick = int(pick)
    if str(got.get("same")).lower() != "true":
        fit = min(fit, FITS["only related"])  # a small model calls a skill for one side of the job a fit
    good = isinstance(pick, int) and not isinstance(pick, bool) and 1 <= pick <= len(skills) and fit > 0
    return {"id": skills[pick - 1]["id"] if good else "", "why": re.sub(r"^(?:the )?skill (?:number |no\. ?|#)?\d+\b", "This skill", brain._line(got.get("why"), 240), flags=re.I), "need": brain._line(got.get("need"), 160), "fit": fit if good else 0.0}


PARTS = {"must": "What must hold", "steps": "How to go about it", "mistakes": "Easy mistakes", "checks": "Check before you finish"}


def build(request: str, understood: dict[str, Any], asked: list[dict[str, Any]]) -> dict[str, Any]:
    some = lambda least, most: {"type": "array", "items": _S, "minItems": least, "maxItems": most}  # noqa: E731
    return _call(
        "You write a skill: a short page that a coding agent reads before it does one job. The agent can program well. It doesn't know this person, and it overlooks what goes wrong in real use.\n"
        "Answer as JSON. name: two to four separate words, such as \"Table booking rules\". about: one sentence that says when to use it.\n"
        "must: what has to hold, taken only from the request and the person's decisions, each as a precise rule that can be checked.\n"
        "steps: the order of the work, the risky part first. Each names a concrete thing of this job.\n"
        "mistakes: what an agent in a hurry gets wrong with exactly this job, and what to do instead.\n"
        "checks: situations to try at the end, each with the result that must come out.\n"
        "Every line is one short sentence. No general advice such as \"write clean code\" or \"test well\". Don't invent numbers, names or wishes. Write in " + understood["language"] + ".",
        _facts(request, understood, asked), _object(name=_S, about=_S, must=some(2, 7), steps=some(3, 6), mistakes=some(2, 5), checks=some(2, 5)), 900)


def read_build(text: str) -> dict[str, Any] | None:
    """The finished page, or None when the model gave nothing usable."""
    from router.sanitizer import sanitize_line

    got = _json(text)
    parts = {k: [line for x in _list(got.get(k)) if isinstance(x, str) and (line := sanitize_line(x, 300))] for k in PARTS}
    name, about = sanitize_line(str(got.get("name") or ""), 60), sanitize_line(str(got.get("about") or ""), 260)
    if not name or not parts["must"] or not parts["steps"]:
        return None
    key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "own-skill"
    page = "\n\n".join(f"## {title}\n" + "\n".join(f"- {line}" for line in parts[k]) for k, title in PARTS.items() if parts[k])
    return {"id": key, "name": name, "about": about, "text": f"---\nname: {key}\ndescription: {json.dumps(about, ensure_ascii=False)}\n---\n# {name}\n\n{page}\n"}


def _json(text: str) -> dict[str, Any]:
    """The first JSON object in the answer, or {}. A small model may add thoughts or stop too early."""
    text = re.sub(r"<think(?:ing)?>.*?</think(?:ing)?>", "", text, flags=re.S | re.I)
    at = text.find("{")
    for _ in range(50):
        if at < 0:
            break
        try:
            got, _end = json.JSONDecoder().raw_decode(text, at)
            if got:
                return got
        except (ValueError, RecursionError):
            pass
        at = text.find("{", at + 1)
    return {}


def _list(value: Any) -> list[Any]:
    """Only a real list. Taking a text apart would give its letters."""
    return value if isinstance(value, list) else []


def _words(text: str) -> set[str]:
    from router.text import tokenize

    return set(tokenize(text))
