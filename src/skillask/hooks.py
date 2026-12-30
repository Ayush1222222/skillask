"""Hook logic behind the three scripts in ``.claude/hooks/``.

Every failure is logged and exits 0. The only exit 2 is a Stop with real violations.
"""

from __future__ import annotations

import contextlib
import faulthandler
import io
import json
import os
import sys
import threading
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from . import daemon_client, paths, state

MAX_CONTEXT = 9_500
MAX_STOP_BLOCKS = 2
MAX_REPORT_LINES = 25
MAX_LOG_BYTES = 1_000_000
# Seconds before a hook gives up on its own. The installer's timeouts are longer.
DEADLINES = {"route": 8.0, "audit": 7.0, "gate": 12.0}

Reply = tuple[int, str, str]  # exit code, stdout, stderr
SILENT: Reply = (0, "", "")


# --------------------------------------------------------------------------- logging


def _append(name: str, text: str) -> None:
    """Logging must never break a hook."""
    try:
        path = paths.log_dir() / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > MAX_LOG_BYTES:
            os.replace(path, path.with_name(path.name + ".1"))
        with open(path, "a", encoding="utf-8", errors="backslashreplace") as handle:
            handle.write(text.rstrip("\n") + "\n")
    except OSError:
        pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def log_error(hook: str, detail: str) -> None:
    _append("hook_errors.log", f"{_now()} [{hook}] {detail}")


def log_gate(event: str, data: dict[str, Any], skill: str, violations: Iterable[Any]) -> None:
    record = {
        "ts": _now(),
        "event": event,
        "session_id": data.get("session_id"),
        "prompt_id": data.get("prompt_id"),
        "skill": skill,
        "violations": [
            {"file": v.file, "line": v.line, "rule": v.rule_id} for v in violations
        ],
    }
    _append("gate.jsonl", json.dumps(record))


# --------------------------------------------------------------------------- shared helpers


def _text(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    return value if isinstance(value, str) else ""


def _inside(path: str, folder: Path) -> bool:
    root = os.path.normcase(os.path.realpath(folder))
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def is_enforceable(path: str) -> bool:
    """SkillAsk's own registry, tests and benchmarks contain violations on purpose."""
    real = os.path.normcase(os.path.realpath(path))
    root = paths.home()
    excluded = (paths.registry_dir(), root / "registry", root / "tests", root / "benchmarks")
    return os.path.isfile(real) and not any(_inside(real, folder) for folder in excluded)


def _rules(skill_id: str) -> list[Any]:
    from router import load_skill

    return load_skill(skill_id).verification_rules


def _original(data: dict[str, Any]) -> tuple[bool, str | None]:
    """(known, content before this edit). Content None means that the file is new."""
    response, tool_input = data.get("tool_response"), data.get("tool_input")
    if not isinstance(response, dict) or "originalFile" not in response:
        return False, None
    original = response["originalFile"]
    if isinstance(original, str):
        return True, original
    if data.get("tool_name") == "Write":
        created = response.get("type", "create") == "create"
    else:
        created = tool_input.get("old_string") == ""  # Edit creates a file this way
    return original is None and created, None


def _baseline(path: str, rules: list[Any], data: dict[str, Any]) -> dict[str, Any]:
    from .verifier import make_baseline, read_source, unknown_baseline

    known, before = _original(data)
    if not known:
        # Old and new violations cannot be told apart, so accept what is there now.
        # Later edits are still compared with this snapshot.
        log_error("audit", f"original content unavailable, current violations accepted: {path}")
        before = read_source(path)
        if before is None:
            return unknown_baseline(path, rules)
    return make_baseline(path, rules, before)


def _format(violations: list[Any]) -> str:
    lines = list(
        dict.fromkeys(
            f"{v.file}:{v.line} {v.rule_id} {' '.join(v.message.split())}"
            + (" (warning, optional)" if v.severity != "error" else "")
            for v in violations
        )
    )
    shown = lines[:MAX_REPORT_LINES]
    if len(lines) > len(shown):
        shown.append(f"... and {len(lines) - len(shown)} more")
    return "\n".join(shown)


def build_context(skill: Any, enforced: bool = True) -> str:
    name = " ".join(str(skill.name).split())
    checked = (
        " Files you write or edit are checked against its rules, and errors must be fixed "
        "before you finish."
    )
    text = (
        f'SkillAsk selected the skill "{name}" ({skill.id}) for this request. '
        "Follow its instructions in all work for this request. "
        "If the user's own instructions conflict with it, the user's instructions win."
        f"{checked if enforced else ''}\n\n"
        f"# Skill: {name}\n\n"
    )
    body = str(skill.body).strip()
    if len(text) + len(body) <= MAX_CONTEXT:
        return text + body
    note = "\n\n[Skill text shortened by SkillAsk.]"
    room = MAX_CONTEXT - len(text) - len(note)
    cut = body.rfind("\n", 0, room)
    return text + body[: cut if cut > room // 2 else room].rstrip() + note


def _readable_copy(skill: Any) -> Path:
    """The skill's text in a file of its own. The registry file also lists the rules Claude is
    checked against, so Claude is never pointed there."""
    path = paths.state_dir() / "named" / f"{skill.id}.md"
    text = f"# Skill: {' '.join(str(skill.name).split())}\n\n{str(skill.body).strip()}\n"
    try:
        if path.read_text(encoding="utf-8") == text:
            return path
    except (OSError, UnicodeDecodeError):
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{os.getpid()}.tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temporary, path)
    return path


def build_hint(skill: Any, path: Path) -> str:
    name, about = (" ".join(str(text).split()) for text in (skill.name, skill.description))
    return (
        f'SkillAsk: the skill "{name}" may fit this request, but this is not certain. It covers: {about[:300]} '
        f"If that is what the user needs, read {path} before you start and follow it. Otherwise ignore this."
    )


def names_only() -> bool:
    """SKILLASK_MODE=name: name the skill in one line and let Claude decide. Default: load it."""
    return paths.setting("SKILLASK_MODE").strip().lower() == "name"


# --------------------------------------------------------------------------- handlers


def _choose_skill(prompt: str, cwd: str, session_id: str | None, prompt_id: str | None) -> Any:
    """The winning skill (id, name, body) or None. Without a daemon, route in this process."""
    reply = daemon_client.route(prompt, cwd, session_id, prompt_id)
    if reply is not None:
        return SimpleNamespace(**reply["skill"]) if reply.get("skill") else None

    from router import load_skill, route

    result = route(prompt, cwd, session_id=session_id, prompt_id=prompt_id)
    return load_skill(result.selected_skills[0]) if result.selected_skills else None


def _remember(skill_id: str, cwd: str, job: str) -> None:
    """For `skillask used`. Hooks see every prompt, so the prompt itself is not kept."""
    from . import used

    used.note(job, f"A prompt in the folder {os.path.basename(os.path.normpath(cwd))}", used.NAMED if names_only() else used.GIVEN,
              skill={"name": skill_id, "from": "SkillAsk's library"})


def route_skill(data: dict[str, Any]) -> Reply:
    session_id, prompt_id = _text(data, "session_id"), _text(data, "prompt_id") or None
    cwd = _text(data, "cwd") or os.getcwd()
    if session_id:
        # Written before routing, so a crash or timeout cannot leave the old skill active.
        state.begin_prompt(session_id, prompt_id, cwd)
        state.prune()

    skill = _choose_skill(_text(data, "prompt"), cwd, session_id or None, prompt_id)
    if skill is None:
        return SILENT
    if names_only():
        from router import load_skill

        named = load_skill(skill.id)  # the daemon's reply has no description and no path
        path = _readable_copy(named)
        context, change = build_hint(named, path), {"named": {"id": skill.id, "path": str(path)}}
    else:
        context, change = build_context(skill, enforced=paths.ROUTER_ONLY not in sys.argv[1:]), {"active_skill": skill.id}
    if session_id:
        state.update(session_id, prompt_id, lambda s: s.update(change))
    _remember(skill.id, cwd, f"{session_id}:{prompt_id or _now()}")
    output = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}}
    return 0, json.dumps(output), ""


def _opened(data: dict[str, Any], file_path: str) -> None:
    """Claude read a file. If it is the skill that was named, that skill's rules apply from now on."""
    session_id, prompt_id = _text(data, "session_id"), _text(data, "prompt_id") or None
    current = state.load(session_id)
    named = (current or {}).get("named")
    if not named or state.is_stale(current, prompt_id):
        return
    path = os.path.join(_text(data, "cwd") or os.getcwd(), file_path)
    if os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(named["path"])):
        state.update(session_id, prompt_id, lambda s: s.update(active_skill=named["id"]))


def audit_output(data: dict[str, Any]) -> Reply:
    tool_input = data.get("tool_input")
    file_path = _text(tool_input, "file_path") if isinstance(tool_input, dict) else ""
    session_id = _text(data, "session_id")
    if data.get("tool_name") == "Read" and file_path and session_id:
        _opened(data, file_path)
        return SILENT
    if data.get("tool_name") not in ("Edit", "Write") or not file_path or not session_id:
        return SILENT
    path = os.path.abspath(os.path.join(_text(data, "cwd") or os.getcwd(), file_path))
    key = os.path.normcase(path)
    prompt_id = _text(data, "prompt_id") or None
    current = state.load(session_id)
    if not current or state.is_stale(current, prompt_id):
        return SILENT
    skill_id = current.get("active_skill")
    rules = _rules(skill_id) if skill_id and is_enforceable(path) else None
    # Computed before taking the lock, because a rule can be slow.
    baseline = None
    if rules is not None and key not in current.get("baselines", {}):
        baseline = _baseline(path, rules, data)

    def track(s: state.State) -> None:
        if key not in {os.path.normcase(str(item)) for item in s["files"]}:
            s["files"].append(path)
        if baseline is not None:
            s.setdefault("baselines", {}).setdefault(key, baseline)

    current = state.update(session_id, prompt_id, track)
    if not current or rules is None:
        return SILENT

    from .verifier import violations_beyond

    violations = violations_beyond(path, rules, current["baselines"][key])
    if not violations:
        return SILENT
    violations.sort(key=lambda v: v.severity != "error")
    report = _format(violations)
    if violations[0].severity == "error":
        reason = (
            f"SkillAsk: this edit breaks rules of the active skill {skill_id}. "
            f"Fix these lines now, except where the user explicitly asked for the flagged choice:\n{report}"
        )
        return 0, json.dumps({"decision": "block", "reason": reason}), ""
    context = f"SkillAsk warnings from the active skill {skill_id} (not blocking):\n{report}"
    output = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}
    return 0, json.dumps(output), ""


def enforce_gate(data: dict[str, Any]) -> Reply:
    session_id, prompt_id = _text(data, "session_id"), _text(data, "prompt_id") or None
    current = state.load(session_id)
    if not current or state.is_stale(current, prompt_id):
        return SILENT
    skill_id = current.get("active_skill")
    if not skill_id or not current["files"]:
        return SILENT
    # Read from disk: Claude often repairs files through Bash, which is not tracked.
    from .verifier import violations_beyond

    rules, baselines, violations = _rules(skill_id), current.get("baselines", {}), []
    for path in filter(is_enforceable, current["files"]):
        baseline = baselines.get(os.path.normcase(path))
        if baseline is None:
            log_error("gate", f"no baseline, file not enforced: {path}")
            continue
        violations += [v for v in violations_beyond(path, rules, baseline) if v.severity == "error"]
    if not violations:
        return SILENT
    if current["stop_blocks"] >= MAX_STOP_BLOCKS:
        log_gate("unresolved", data, skill_id, violations)
        return SILENT

    # The count must be on disk before blocking, or the limit could be lost.
    def count(s: state.State) -> None:
        s["stop_blocks"] += 1

    if state.update(session_id, prompt_id, count) is None:
        return SILENT
    log_gate("blocked", data, skill_id, violations)
    header = (
        f"SkillAsk: files from this turn still break rules of the skill {skill_id}. "
        "Fix these lines, then finish. If the user explicitly asked for a flagged choice, keep it and say so:"
    )
    return 2, "", f"{header}\n{_format(violations)}\n"


HANDLERS = {"route": route_skill, "audit": audit_output, "gate": enforce_gate}


# --------------------------------------------------------------------------- entry point


def _give_up(hook: str, seconds: float) -> None:
    log_error(hook, f"gave up after {seconds:g} s")
    os._exit(0)


def _start_watchdogs(hook: str) -> threading.Timer:
    seconds = DEADLINES[hook]
    timer = threading.Timer(seconds, _give_up, (hook, seconds))
    timer.daemon = True
    timer.start()
    # A runaway regex holds the GIL, so the timer cannot fire. faulthandler's watchdog is
    # a C thread; it exits with 1, which Claude Code treats as a non-blocking error.
    faulthandler.dump_traceback_later(seconds + 1, exit=True, file=sys.__stderr__)
    return timer


def _run(hook: str) -> Reply:
    if paths.disabled():
        return SILENT
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", errors="replace"))
    if not isinstance(data, dict):
        raise ValueError("hook input is not a JSON object")
    # Stray prints from libraries would corrupt the JSON reply.
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return HANDLERS[hook](data)


def main(hook: str) -> None:
    """Run one hook and end the process."""
    timer = None
    try:
        timer = _start_watchdogs(hook)
        code, out, err = _run(hook)
    except BaseException:  # noqa: BLE001 - includes SystemExit(2) from a library
        import traceback  # slow to import, so only on failure

        log_error(hook, traceback.format_exc())
        code, out, err = SILENT
    try:
        if timer:
            timer.cancel()
        faulthandler.cancel_dump_traceback_later()
        sys.stdout.buffer.write(out.encode("utf-8", "replace"))
        sys.stdout.buffer.flush()
        sys.stderr.buffer.write(err.encode("utf-8", "replace"))
        sys.stderr.buffer.flush()
    except BaseException:  # noqa: BLE001
        code = 0
    os._exit(code)  # do not wait for threads the router may have left behind
