"""The asking brain: works out what a person wants, with a few good questions, before any work starts.

One model call per round, to the model that `providers.choose()` returns: a local one unless the owner chose otherwise.
If that call fails, the person gets their own request back unchanged, with the reason. A longer version, with fixed thinking steps and a score for each question, was tested against a
plain "ask if needed" prompt on 14 pretend people: 88% and 89% of their needs found, at twice the price. So it is short.
Those tests used Claude Sonnet through Claude Code. Small local models ask worse questions: see docs/LOCAL_MODELS.md.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import paths, providers
from .providers import BadAnswer, BrainError, NotReady, Provider

MODEL = providers.CLAUDE
# In the test the first four questions brought something new 72% of the time, the next four 16%, later ones never.
MAX_ROUNDS, PER_ROUND, TIMEOUT = 2, 4, 120
LOCAL_TIMEOUT = 300  # a model on a laptop's processor needs a minute or more
YOU_DECIDE = "You decide"

_TEXT = {"type": "string"}
_LIST = {"type": "array", "items": _TEXT}


def _object(**fields: Any) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


BRIEF = _object(goal=_TEXT, must=_LIST, assumptions=_LIST, skill=_TEXT, skill_reason=_TEXT)
SCHEMA = _object(
    questions={"type": "array", "items": _object(question=_TEXT, topic=_TEXT, options=_LIST, several={"type": "boolean"})},
    brief=BRIEF,
)

# Added to the instructions for every model except the one behind Claude Code, which gets the prompt as it was tested.
FORM = """

The questions go to a person who may not write code. Ask about their situation: who uses it, how often, on what, and what must not go wrong. Never ask which skill to use, what the goal is, or anything the request already says. A small job with every detail given needs no questions.

Answer with one JSON object and nothing else:
{"questions": [{"question": "...", "topic": "...", "options": ["...", "..."], "several": false}], "brief": {"goal": "...", "must": ["..."], "assumptions": ["..."], "skill": "...", "skill_reason": "..."}}
"questions" is [] when nothing important is missing. Options are short answers the person can pick. "several" is true only when picking more than one makes sense. "topic" is one word, such as people, timing or safety, and "taste" only for how something looks. Write in the language of the request."""


def _claude() -> str:
    found = shutil.which("claude")
    if not found:
        raise BrainError("Claude Code was not found")
    if os.name == "nt" and not found.lower().endswith(".exe"):
        real = Path(found).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
        return str(real) if real.is_file() else found
    return found


def plan_env() -> dict[str, str]:
    """The person's own sign-in. No API key, no session variables, no SkillGate settings."""
    return {k: v for k, v in os.environ.items()
            if not k.upper().startswith(("ANTHROPIC_", "CLAUDE_CODE_USE_", "SKILLGATE_"))
            and (not k.upper().startswith("CLAUDE") or k.upper() in {"CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_GIT_BASH_PATH"})}


def ask_model(system: str, message: str, schema: dict[str, Any], model: str = MODEL, effort: str = "medium") -> tuple[dict[str, Any], dict[str, Any]]:
    """One call without tools, settings, hooks or memory, in an empty folder. Returns (answer, facts about the call)."""
    folder = Path(tempfile.mkdtemp(prefix="skillgate-brain-"))
    started = time.monotonic()
    try:
        (folder / "system.md").write_text(system, encoding="utf-8")
        done = subprocess.run(
            [_claude(), "-p", "--model", model, "--effort", effort, "--system-prompt-file", str(folder / "system.md"),
             "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
             "--output-format", "json", "--json-schema", json.dumps(schema)],
            input=message, capture_output=True, text=True, encoding="utf-8", cwd=folder, env=plan_env(), timeout=TIMEOUT)
    except subprocess.TimeoutExpired as error:
        raise BrainError(f"no answer within {TIMEOUT} seconds") from error
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    try:
        reply = json.loads(done.stdout)
    except ValueError as error:
        raise BrainError("Claude Code gave no readable answer") from error
    answer = reply.get("structured_output")
    if reply.get("is_error") or not isinstance(answer, dict):
        raise BrainError(str(reply.get("result") or "the answer had the wrong form")[:300])
    return answer, {"seconds": round(time.monotonic() - started, 1), "models": sorted(reply.get("modelUsage") or {}), "list_price_usd": reply.get("total_cost_usd")}


def _line(value: Any, most: int) -> str:
    return " ".join(value.split())[:most] if isinstance(value, str) else ""


def _lines(value: Any, most: int = 300) -> list[str]:
    return [line for v in value[:20] if (line := _line(v, most))] if isinstance(value, list) else []


def check(answer: Any) -> dict[str, Any]:
    """The answer in the agreed form. Questions that nobody could answer are dropped, and nothing is ever filled in.

    Raises BadAnswer when it has no usable form, or when it holds questions but not one of them is usable: calling
    such a request complete would be a lie.
    """
    raw, brief = (answer.get("questions"), answer.get("brief")) if isinstance(answer, dict) else (None, None)
    if not isinstance(raw, list) or not isinstance(brief, dict):
        raise BadAnswer('it must be one JSON object with a "questions" list and a "brief" object')
    questions = []
    for q in raw[:20]:
        q = q if isinstance(q, dict) else {}
        text, options = _line(q.get("question"), 500), _lines(q.get("options"), 200)
        if text and len({_plain(o) for o in options}) >= 2:
            questions.append({"question": text, "topic": _line(q.get("topic"), 60), "options": options, "several": q.get("several") is True})
    if raw and not questions:
        raise BadAnswer("every question needs its text and two to four different options")
    return {"questions": questions, "brief": {
        "goal": _line(brief.get("goal"), 600), "must": _lines(brief.get("must")), "assumptions": _lines(brief.get("assumptions")),
        "skill": _line(brief.get("skill"), 100), "skill_reason": _line(brief.get("skill_reason"), 300)}}


def _seconds() -> float:
    try:
        return min(max(float(paths.setting("SKILLGATE_THINK_TIMEOUT") or LOCAL_TIMEOUT), 5), 1800)
    except ValueError:
        return LOCAL_TIMEOUT


def _ask(provider: Provider, system: str, message: str, stopped: Callable[[], bool] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """The checked answer and facts about the call. A bad answer gets one chance to be repaired."""
    if provider.kind == "claude-code":
        answer, call = ask_model(system, message, SCHEMA, provider.model)
        return check(answer), call
    started, limit, text = time.monotonic(), _seconds(), ""
    messages = [{"role": "system", "content": system + FORM}, {"role": "user", "content": message}]
    for repaired in (False, True):
        try:
            text = ""
            text = providers.ask(provider, messages, SCHEMA, seconds=max(limit - (time.monotonic() - started), 1), stopped=stopped)
            return check(providers.extract(text)), {"seconds": round(time.monotonic() - started, 1), "models": [provider.model], "repaired": repaired}
        except BadAnswer as error:
            if repaired:
                raise BadAnswer(f"its answer could not be used, twice: {error}") from None
            messages = messages[:2] + ([{"role": "assistant", "content": text[:4000]}] if text else []) + [
                {"role": "user", "content": f"That answer can't be used: {error}. Send the whole JSON object again, complete and shorter."}]
    raise AssertionError("unreachable")


def _plain(text: str) -> str:
    return " ".join(text.lower().split())


def usable(questions: list[dict[str, Any]], answers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drops repeated questions and ones without a real choice. At most four stay."""
    asked, kept = {_plain(a["question"]) for a in answers}, []
    for q in questions:
        options = list({_plain(o): o.strip() for o in q["options"] if o.strip()}.values())[:4]
        if len(options) >= 2 and _plain(q["question"]) not in asked:
            asked.add(_plain(q["question"]))
            kept.append(q | {"options": options})
    return kept[:PER_ROUND]


def for_claude(request: str, answers: list[dict[str, Any]]) -> str:
    """The message to work from: the request and only what the person answered.

    The brief isn't passed on. In tests it added options nobody asked for, and the work got worse.
    """
    said = [f"- {a['question']} {a['answer']}" for a in answers if a["answer"] != YOU_DECIDE]
    return request + ("\n\nMore about what I need:\n" + "\n".join(said) if said else "")


def _by_code(request: str, questions: list[dict[str, Any]], skill: str, done: int, provider: Provider) -> dict[str, Any]:
    """A round that needs no model: the fixed questions, or nothing to ask because the job is tiny."""
    brief = {"goal": _line(request, 600), "must": [], "assumptions": [], "skill": skill, "skill_reason": "It matches your request best." if skill != "none" else ""}
    return {"step": "ask" if questions else "go", "questions": questions, "brief": brief, "round": done + 1, "call": None, "model": provider.public()}


def think(state: dict[str, Any], provider: Provider | None = None, stopped: Callable[[], bool] | None = None) -> dict[str, Any]:
    """One round. `state`: request, files, taste, skills, answers [{question, answer}], round (from 0).

    Returns {"step": "ask", "questions", "brief"} or {"step": "go", "brief"}. The brief is always there, so the
    person can stop at any time. Everything that was guessed is in brief["assumptions"].
    When no model could be asked it returns {"step": "not_asked", "reason"}, without questions or a brief.
    With state["rules"], other models than Claude Code get help from code: the fixed questions come first, tiny jobs get
    none, and the model chooses from the few skills that the router found instead of all of them.
    `stopped` is checked while waiting, and ends the call when it returns True.
    """
    if not str(state.get("request", "")).strip():
        raise BrainError("there is no request")
    answers = list(state.get("answers") or [])
    backup = state.get("router")  # what the offline router chose, if it was asked
    skills = list(state.get("skills") or [])
    done = int(state.get("round") or 0)
    system = Path(__file__).with_name("brain_prompt.md").read_text(encoding="utf-8")
    facts = {"request": state["request"], "facts_from_files": state.get("files") or "none", "chosen_in_the_past": state.get("taste") or [],
             "questions_and_answers": answers, "skills": skills, "rounds_left": MAX_ROUNDS - done}
    try:
        provider = provider or providers.choose()
        if state.get("rules") and provider.kind != "claude-code":  # Sonnet was tested without these, and does well
            from . import must_ask, shortlist

            listed = shortlist.shortlist(state["request"])
            backup, near = listed["best"], [s["id"] for s in listed["skills"]]
            if listed["small"]:
                return _by_code(state["request"], [], "none", done, provider)
            skills = [s for i in near for s in skills if s["id"] == i]
            fixed = must_ask.questions(state["request"], shortlist.kind(state["request"], backup)) if done == 0 else []
            if fixed:
                return _by_code(state["request"], fixed, backup, done, provider)
        if provider.kind != "claude-code":
            # The skills are the same every time. In front, and short, a local model has to read them only once.
            del facts["skills"]
            system += "\n\nThe skills:\n" + "\n".join(f"- {s['id']}: {s.get('about', '')}" for s in skills)
        thought, call = _ask(provider, system, json.dumps(facts, ensure_ascii=False, indent=1), stopped)
    except BrainError as error:
        reason = str(error) if isinstance(error, NotReady) or not provider else f"{provider.label} ({provider.model}) failed: {error}"
        return {"step": "not_asked", "reason": reason, "questions": [], "brief": None, "round": done, "call": None,
                "model": provider.public() if provider else None}
    brief = thought["brief"]
    known = {s["id"] for s in skills}
    if backup in known and brief["skill"] not in known:
        brief["skill"], brief["skill_reason"] = backup, "It matches your request best."
    # Small local models name a skill for almost anything, "thanks" included. They may choose between skills, not whether.
    if brief["skill"] not in known or (backup == "none" and provider.local):
        brief["skill"] = "none"
    questions = usable(thought["questions"], answers) if done < MAX_ROUNDS else []
    return {"step": "ask" if questions else "go", "questions": questions, "brief": brief, "round": done + 1, "call": call,
            "model": provider.public()}
