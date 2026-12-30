"""SkillAsk's order of thinking, for any request:

1. Understand it, and list the decisions that only the person can make.
2. Ask about the most important open one. An answer may open a deeper decision, which is then asked about in the same way.
3. After every answer, work out the confidence CF. Below ENOUGH, go back to 2.
4. Look through the library. If a skill fits with confidence FITTING or more, take it (route). If none does, write one from
   the answers (construct).

    CF = weight of the settled decisions / weight of all decisions

The most important decision weighs most. A decision that an answer opened weighs half of the one it came from, and going
deeper than DEEPEST isn't possible, so CF falls when something new comes up and still always gets there. The code works
CF out. A small model that is asked how sure it is says "very" almost every time.

A state is plain data. When it has a "call", put that to the model and pass its text to `heard`. When it has an "ask", put
that to the person and pass the answer to `answered`. When "phase" is "done", `skill` says what was found or written.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import brain, decide

ENOUGH, FITTING = 0.8, 0.7
WEIGHTS = (4.0, 3.0, 2.0, 2.0, 1.0)
DEEPEST, MOST = 2, 8  # levels below a first decision, and questions in all
State = dict[str, Any]
# Sides that a short list of decisions gets as well. Without them, two answers would already look like certainty.
SIDES = ("What must happen when something is missing, late or goes wrong", "Which rule, number or limit has to hold", "Who may see it and who may change it", "Where the information comes from")
LEAST = 4


def confidence(decisions: list[dict[str, Any]]) -> float:
    whole = sum(d["weight"] for d in decisions)
    return round(sum(d["weight"] for d in decisions if d["settled"]) / whole, 2) if whole else 0.0


def begin(request: str) -> State:
    return {"request": request, "phase": "understand", "understood": None, "decisions": [], "asked": [], "about": -1, "refused": "", "tries": 0,
            "confidence": 0.0, "path": [], "found": [], "choice": None, "skill": None, "ask": None, "call": decide.understand(request)}


def _next(s: State) -> State:
    """Asks about the heaviest open decision, or goes on to the skill when CF is high enough."""
    s["confidence"] = confidence(s["decisions"])
    still = [n for n, d in enumerate(s["decisions"]) if not d["settled"]]
    if s["understood"]["size"] == "tiny" or s["confidence"] >= ENOUGH or not still or len(s["asked"]) >= MOST:
        return enough(s)
    s["about"] = max(still, key=lambda n: (s["decisions"][n]["weight"], -n))
    s["phase"], s["ask"] = "ask", None
    s["call"] = decide.ask(s["request"], s["understood"], s["asked"], s["decisions"][s["about"]]["what"], s["refused"])
    return s


def enough(s: State) -> State:
    """On to the skill: CF is high enough, or the person doesn't want more questions."""
    s["ask"], s["call"], s["refused"] = None, None, ""
    if s["understood"]["size"] == "tiny":
        s["phase"] = "done"
        return s
    from .in_page import look

    s["found"] = look(s["request"], s["understood"])
    if not s["found"]:
        return construct(s)
    s["phase"] = "choose"
    s["call"] = decide.choose(s["request"], s["understood"], s["asked"], s["found"])
    return s


def construct(s: State) -> State:
    s["phase"], s["call"], s["tries"] = "build", decide.build(s["request"], s["understood"], s["asked"]), 0
    return s


def heard(s: State, text: str) -> State:
    """What the model said to the last call."""
    phase = s["phase"]
    s["call"] = None
    if phase == "understand":
        u = s["understood"] = decide.read_understand(text, s["request"])
        found = u["decisions"] + [{"what": side, "said": False} for side in SIDES[:max(0, LEAST - len(u["decisions"]))]]
        s["decisions"] = [{"what": d["what"], "weight": WEIGHTS[n], "settled": d["said"], "from": -1, "depth": 0} for n, d in enumerate(found)]
        return _next(s)
    if phase == "ask":
        got = decide.read_question(text, s["request"], s["asked"])
        if "refused" in got:
            s["tries"] += 1
            s["refused"] = got["refused"]
            s["path"].append({"refused": got["refused"], "why": got["why"]})
            if s["tries"] > 1:  # it can't find a good question for this one, so the agent will have to decide it
                s["decisions"][s["about"]]["settled"], s["tries"], s["refused"] = True, 0, ""
            return _next(s)
        s["tries"], s["refused"] = 0, ""
        last = s["asked"][-1]["node"] if s["asked"] else -1
        if last >= 0 and got["opened"] and s["decisions"][last]["depth"] < DEEPEST and not any(decide._same(got["opened"], d["what"], s["request"]) for d in s["decisions"]):
            above = s["decisions"][last]
            s["decisions"].append({"what": got["opened"], "weight": above["weight"] / 2, "settled": False, "from": last, "depth": above["depth"] + 1})
            s["about"] = len(s["decisions"]) - 1
            s["confidence"] = confidence(s["decisions"])
        s["ask"] = {"question": got["question"], "options": got["options"], "raw": got["raw"], "about": s["decisions"][s["about"]]["what"], "node": s["about"]}
        return s
    if phase == "choose":
        s["choice"] = decide.read_choose(text, s["found"])
        if s["choice"]["fit"] >= FITTING:
            s["phase"], s["skill"] = "done", {"how": "route", "id": s["choice"]["id"]}
            return s
        return construct(s)
    if phase == "build":
        made = decide.read_build(text)
        s["phase"], s["skill"] = "done", ({"how": "construct"} | made) if made else None
    return s


def answered(s: State, answer: str) -> State:
    """The person's answer. "You decide" settles a decision too: then the agent may choose."""
    ask, answer = s["ask"], " ".join(answer.split())[:1000] or brain.YOU_DECIDE
    s["asked"].append(ask | {"answer": answer})
    s["decisions"][ask["node"]]["settled"] = True
    s["path"].append({"question": ask["question"], "answer": answer, "confidence": confidence(s["decisions"])})
    return _next(s)


def think(s: State, model: Callable[[dict[str, Any]], str]) -> State:
    """Goes on until the person is needed, or the skill is there."""
    while s["call"]:
        s = heard(s, model(s["call"]))
    return s
