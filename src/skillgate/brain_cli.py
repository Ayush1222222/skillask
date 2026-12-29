"""`skillgate think`: the asking brain for a person at the keyboard, or one round at a time for a program."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import brain, paths
from .providers import NotReady, Provider, choose

KEEP = 20  # remembered taste choices, newest last


def catalogue() -> list[dict[str, Any]]:
    """The skills to choose from, with what our own tests showed about each."""
    return json.loads(Path(__file__).with_name("catalogue.json").read_text(encoding="utf-8"))


def _taste_file() -> Path:
    return paths.log_dir() / "taste.json"


def taste() -> list[dict[str, str]]:
    """Taste chosen in earlier sessions. Kept on this computer only."""
    try:
        kept = json.loads(_taste_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return kept if isinstance(kept, list) else []


def remember(chosen: list[dict[str, str]]) -> None:
    if chosen:
        new = {c["question"] for c in chosen}
        kept = [t for t in taste() if t.get("question") not in new] + chosen
        _taste_file().parent.mkdir(parents=True, exist_ok=True)
        _taste_file().write_text(json.dumps(kept[-KEEP:], ensure_ascii=False, indent=1), encoding="utf-8")


PRIVATE = re.compile(r"env|secret|passw|token|credential|key", re.I)


def files_in(folder: str | Path, request: str = "") -> str:
    """Names of the files, and the first three lines of data files that the request names. Nothing else is sent."""
    try:
        found = sorted(p for p in Path(folder).iterdir() if not p.name.startswith("."))
    except OSError:
        return "none"
    if not found:
        return "The folder is empty."
    more = f" and {len(found) - 40} more" if len(found) > 40 else ""
    facts = ["Files in the folder: " + ", ".join(p.name + ("/" if p.is_dir() else "") for p in found[:40]) + more]
    for path in found:
        inside = sorted(path.iterdir())[:1] if path.is_dir() and re.search(rf"\bfolder {re.escape(path.name)}\b", request) else []
        for p in inside or ([path] if path.name in request else []):
            if p.is_file() and p.suffix.lower() in {".csv", ".json", ".jsonl", ".txt", ".log", ".md"} and not PRIVATE.search(p.name):
                with p.open("rb") as f:
                    start = f.read(600)
                facts.append(f"{p.relative_to(folder).as_posix()} begins: " + " / ".join(start.decode("utf-8", "replace").splitlines()[:3]))
    return "\n".join(facts)


def read_answer(text: str, options: list[str]) -> str:
    """Numbers pick options, other words are the person's own answer, nothing means skip."""
    text = text.strip()
    if not text:
        return brain.YOU_DECIDE
    parts = text.replace(",", " ").split()
    if all(p.isdecimal() and 1 <= int(p) <= len(options) for p in parts):
        return "; ".join(dict.fromkeys(options[int(p) - 1] for p in parts))
    return text


def show(message: str, brief: dict[str, Any], out: Callable[[str], None]) -> None:
    out("\nGive your coding agent this:\n\n" + message)
    if brief["assumptions"]:
        out("\nStill open. The agent will decide these, so add a line above if one matters to you:")
        for line in brief["assumptions"]:
            out(f"  - {line}")
    out(f"\nSkill: {brief['skill']}. {brief['skill_reason']}")


def _not_asked(step: dict[str, Any], message: str, asked_before: bool, out: Callable[[str], None]) -> dict[str, Any]:
    out(f"\nNot asked{' again' if asked_before else ''}, because {step['reason']}")
    out(f"\nYour request{' with the answers you gave' if asked_before else ', unchanged'}:\n\n{message}")
    return {"message": message, "skill": "none", "step": "not_asked"}


def talk(request: str, folder: str, ask: Callable[[str], str] = input, out: Callable[[str], None] = print,
         kind: str = "", model: str = "") -> dict[str, Any]:
    state: dict[str, Any] = {"request": request, "files": files_in(folder, request), "taste": taste(), "skills": catalogue(), "answers": [], "round": 0, "rules": True}
    chosen: list[dict[str, str]] = []
    try:
        provider: Provider = choose(kind, model)
    except NotReady as error:
        return _not_asked({"reason": str(error)}, request, False, out)
    where = "on this computer, so nothing is sent out" if provider.local else f"through {provider.label}, so your request leaves this computer"
    out(f"Thinking about what to ask, with {provider.model} {where}.")
    while True:
        step = brain.think(state, provider)
        if step["step"] == "not_asked":
            remember(chosen)
            return _not_asked(step, brain.for_claude(request, state["answers"]), bool(state["answers"]), out)
        state["round"] = step["round"]
        if step["step"] == "go":
            break
        out("\nType a number or your own words. Press Enter to skip, and I'll use my best guess.")
        for q in step["questions"]:
            labels = q["options"]
            out(f"\n{q['question']}" + (" (you can pick several, such as 1 3)" if q["several"] else ""))
            for number, label in enumerate(labels, 1):
                out(f"  {number}. {label}" + ("  <- my guess" if number == 1 else ""))
            answer = read_answer(ask("> "), labels)
            state["answers"].append({"question": q["question"], "answer": answer})
            if "taste" in q["topic"].lower() and answer != brain.YOU_DECIDE:
                chosen.append({"question": q["question"], "answer": answer})
        out("\nThinking about your answers.")
    remember(chosen)
    message = brain.for_claude(request, state["answers"])
    show(message, step["brief"], out)
    return {"message": message, "skill": step["brief"]["skill"], "step": "go"}


def one_round(path: str, kind: str = "", model: str = "") -> dict[str, Any]:
    """For programs: reads {"request", "files", "answers", "round"} and returns the questions, or the final brief."""
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8-sig")
    state = json.loads(text)
    if not isinstance(state, dict):
        raise brain.BrainError("the state must be a JSON object")
    state = {"skills": catalogue(), "taste": taste(), "rules": True} | state
    try:
        step = brain.think(state, choose(kind, model))
    except NotReady as error:
        step = {"step": "not_asked", "reason": str(error), "round": state.get("round") or 0, "questions": [], "brief": None, "model": None}
    message = brain.for_claude(state["request"], state.get("answers") or [])
    return {k: step[k] for k in ("step", "reason", "round", "questions", "brief", "model") if k in step} | {"message": message}
