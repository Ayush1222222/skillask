"""Add, remove and inspect SkillGate's entries in ``<project>/.claude/settings.json``."""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from . import daemon, paths

# `python missing.py` exits 2, which Claude Code reads as "block". Running the script
# through this bootstrap turns a missing file into a harmless exit 0. The comment is the
# marker that identifies our entries, even after SKILLGATE_HOME has moved.
MARKER = "skillgate-hook"
BOOTSTRAP = (
    f"import os,sys; p=sys.argv[1]  # {MARKER}\n"
    "if os.path.isfile(p):\n"
    "    exec(compile(open(p,'rb').read(),p,'exec'),{'__name__':'__main__','__file__':p})"
)

# event -> (script, matcher, timeout in seconds; longer than skillgate.hooks.DEADLINES)
HOOKS: dict[str, tuple[str, str | None, int]] = {
    "UserPromptSubmit": ("route_skill.py", None, 12),
    "PostToolUse": ("audit_output.py", "Edit|Write", 10),
    "Stop": ("enforce_gate.py", None, 15),
}


class InstallError(Exception):
    """A problem the user has to fix; nothing was changed."""


def settings_path(project: str | Path) -> Path:
    return Path(project).expanduser().absolute() / ".claude" / "settings.json"


def interpreter() -> Path:
    """The venv python of SKILLGATE_HOME, else the running one. Never resolves symlinks,
    because a resolved venv python loses its packages."""
    relative = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    candidate = paths.home() / ".venv" / relative
    return candidate if candidate.is_file() else Path(os.path.abspath(sys.executable))


def script_path(event: str) -> Path:
    return paths.home() / ".claude" / "hooks" / HOOKS[event][0]


def desired_group(event: str, router_only: bool = False) -> dict[str, Any]:
    _, matcher, timeout = HOOKS[event]
    flags = [paths.ROUTER_ONLY] if router_only else []
    entry = {
        "type": "command",
        "command": str(interpreter()),
        "args": ["-I", "-c", BOOTSTRAP, str(script_path(event)), *flags],
        "timeout": timeout,
    }
    return {"matcher": matcher, "hooks": [entry]} if matcher else {"hooks": [entry]}


def events(router_only: bool) -> list[str]:
    return ["UserPromptSubmit"] if router_only else list(HOOKS)


def _is_router_only(ours: dict[str, list[dict[str, Any]]]) -> bool:
    return any(paths.ROUTER_ONLY in group["hooks"][0]["args"] for group in ours.get("UserPromptSubmit", []))


def _entry_script(entry: dict[str, Any]) -> Path:
    """The script follows the bootstrap; flags may come after it."""
    args = [str(arg) for arg in entry["args"]]
    position = next(i for i, arg in enumerate(args) if f"# {MARKER}" in arg)
    return Path(args[position + 1] if position + 1 < len(args) else "")


# --------------------------------------------------------------------------- settings file


def _load(path: Path) -> tuple[dict[str, Any], str | None]:
    """Return (settings, original text or None). Refuses anything we could damage."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            text = handle.read()
    except FileNotFoundError:
        return {}, None
    except (OSError, UnicodeDecodeError) as exc:
        raise InstallError(f"cannot read {path}: {exc}") from exc
    if not text.strip():
        return {}, text
    try:
        settings = json.loads(text)
    except ValueError as exc:
        raise InstallError(f"{path} is not valid JSON ({exc}); fix it first") from exc
    if not isinstance(settings, dict):
        raise InstallError(f"{path} must contain a JSON object")
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, dict) or not all(isinstance(groups, list) for groups in hooks.values()):
        raise InstallError(f'"hooks" in {path} does not have the expected structure')
    return settings, text


def _save(path: Path, settings: dict[str, Any], original: str | None) -> None:
    indent = re.search(r"\n([ \t]+)\S", original or "")
    text = json.dumps(settings, indent=indent.group(1) if indent else 2, ensure_ascii=False) + "\n"
    if "\r\n" in (original or ""):
        text = text.replace("\n", "\r\n")
    target = Path(os.path.realpath(path))  # keep a symlinked settings file a symlink
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        with open(temp, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        if target.exists():
            shutil.copymode(target, temp)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def _backups(path: Path) -> list[Path]:
    return sorted(path.parent.glob(f"{path.name}.skillgate-backup-*"))


def _backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = path.with_name(f"{path.name}.skillgate-backup-{stamp}")
    shutil.copy2(path, target)
    return target


# --------------------------------------------------------------------------- our entries


def _is_ours(entry: Any) -> bool:
    args = entry.get("args") if isinstance(entry, dict) else None
    return isinstance(args, list) and any(isinstance(arg, str) and f"# {MARKER}" in arg for arg in args)


def _our_groups(settings: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Event -> groups that hold our entries, reduced to those entries."""
    found: dict[str, list[dict[str, Any]]] = {}
    for event, groups in (settings.get("hooks") or {}).items():
        for group in groups:
            entries = group.get("hooks") if isinstance(group, dict) else None
            for entry in entries if isinstance(entries, list) else []:
                if _is_ours(entry):
                    found.setdefault(event, []).append({**group, "hooks": [entry]})
    return found


def _without_ours(settings: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(settings)
    if not _our_groups(settings):
        return result
    for event, groups in list(result["hooks"].items()):
        kept, removed = [], False
        for group in groups:
            entries = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(entries, list) and any(map(_is_ours, entries)):
                removed = True
                group["hooks"] = [entry for entry in entries if not _is_ours(entry)]
                if not group["hooks"]:
                    continue
            kept.append(group)
        if kept or not removed:
            result["hooks"][event] = kept
        else:
            del result["hooks"][event]
    if not result["hooks"]:
        del result["hooks"]
    return result


# --------------------------------------------------------------------------- checks


def runtime_problems() -> list[str]:
    """Everything that would stop the hooks from working, apart from the settings file."""
    problems = [f"hook script not found: {script_path(e)}" for e in HOOKS if not script_path(e).is_file()]
    python = interpreter()
    if not python.is_file():
        return [*problems, f"Python interpreter not found: {python}"]
    probe = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "import yaml, skillgate.hooks, skillgate.verifier; from router import route, load_skill"
    )
    try:
        done = subprocess.run(
            [str(python), "-I", "-c", probe, str(paths.home() / "src")],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=30,
        )
        if done.returncode:
            detail = (done.stderr.strip().splitlines() or ["no output"])[-1]
            problems.append(f"the hooks cannot import their code: {detail}")
    except (OSError, subprocess.SubprocessError) as exc:
        problems.append(f"cannot run {python}: {exc}")
    registry = paths.registry_dir()
    if not any(registry.glob("*.md")):
        problems.append(f"no skills found in {registry}")
    return problems


def install(project: str | Path, router_only: bool = False) -> str:
    """Install all three hooks, or only the routing one. Replaces whichever mode was there."""
    root = Path(project).expanduser().absolute()
    if not root.is_dir():
        raise InstallError(f"project folder does not exist: {root}")
    path = settings_path(root)
    settings, original = _load(path)
    if problems := runtime_problems():
        raise InstallError("SkillGate is not ready:\n  " + "\n  ".join(problems))
    desired = {event: [desired_group(event, router_only)] for event in events(router_only)}
    mode = " (router only)" if router_only else ""
    if _our_groups(settings) == desired:
        return f"SkillGate is already installed{mode} in {path}"
    updated = _without_ours(settings)
    hooks = updated.setdefault("hooks", {})
    for event, groups in desired.items():
        hooks.setdefault(event, []).extend(groups)
    message = f"SkillGate hooks installed{mode} in {path}"
    if original is not None:
        message += f"\nBackup: {_backup(path)}"
    _save(path, updated, original)
    return message


def uninstall(project: str | Path) -> str:
    path = settings_path(project)
    settings, original = _load(path)
    if not _our_groups(settings):
        return f"SkillGate is not installed in {path}"
    updated = _without_ours(settings)
    if not updated and not _backups(path):
        path.unlink()  # install created this file
    else:
        _save(path, updated, original)
    return f"SkillGate hooks removed from {path}"


def _hooks_disabled_in(project: str | Path) -> list[Path]:
    folder = settings_path(project).parent
    found = []
    for path in (folder / "settings.json", folder / "settings.local.json", Path.home() / ".claude" / "settings.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("disableAllHooks") is True:
            found.append(path)
    return found


def status(project: str | Path) -> tuple[bool, list[str]]:
    """Return (healthy, report lines). Not installed counts as not healthy."""
    path = settings_path(project)
    lines = [f"Settings: {path}", f"Home:     {paths.home()}"]
    try:
        settings, _ = _load(path)
    except InstallError as exc:
        return False, [*lines, f"BROKEN: {exc}"]
    ours = _our_groups(settings)
    if not ours:
        return False, [*lines, "Not installed. Run: skillgate install"]

    problems: list[str] = []
    router_only = _is_router_only(ours)
    expected = events(router_only)
    lines.append("Mode:     " + ("router only (no enforcement)" if router_only else "full (routing and enforcement)"))
    lines.append(daemon.status_line())
    for event in expected:
        groups = ours.pop(event, [])
        if len(groups) != 1:
            problems.append(f"{event}: expected 1 SkillGate hook, found {len(groups)}")
        elif groups[0] != desired_group(event, router_only):
            problems.append(f"{event}: entry is outdated; run: skillgate install")
        for group in groups:
            entry = group["hooks"][0]
            command, script = Path(str(entry.get("command"))), _entry_script(entry)
            problems += [f"{event}: file not found: {p}" for p in (command, script) if not p.is_file()]
    problems += [f"unexpected SkillGate hook under {event}; run: skillgate install" for event in ours]
    problems += [f'hooks are switched off by "disableAllHooks" in {p}' for p in _hooks_disabled_in(project)]
    problems += runtime_problems()
    if paths.disabled():
        problems.append("SKILLGATE_DISABLED is set, so every hook is a no-op")
    if problems:
        return False, [*lines, *(f"BROKEN: {p}" for p in problems)]
    return True, [*lines, f"Installed: {', '.join(expected)}", f"Registry: {paths.registry_dir()}", "OK"]
