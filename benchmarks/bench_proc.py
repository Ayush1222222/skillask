"""Subprocess helpers: claude lookup, a clean child environment, and hard timeouts."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ALLOWED_TOOLS = ("Skill", "Read", "Write", "Edit", "Glob", "Grep")

# Inherited session variables change how a child behaves (CLAUDE_CODE_SIMPLE even turns hooks
# off), so they are all dropped except the few that select where or how to authenticate.
_KEEP = {
    "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_GIT_BASH_PATH",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
}
_DROP = {"AI_AGENT", "SKILLGATE_DISABLED", "SKILLGATE_LOG_PROMPTS"}

_active: set[subprocess.Popen] = set()
_active_lock = threading.Lock()


def child_env(base: dict[str, str] | None = None, **extra: str) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    for key in list(env):
        upper = key.upper()
        if upper in _DROP or (upper.startswith("CLAUDE") and upper not in _KEEP):
            del env[key]
    env.update(extra)
    return env


def find_claude() -> str | None:
    """Prefer the real executable behind the npm shim: no cmd.exe layer to quote through or orphan."""
    found = shutil.which("claude")
    if not found:
        return None
    if os.name == "nt" and not found.lower().endswith(".exe"):
        real = Path(found).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
        if real.is_file():
            return str(real)
    return found


def claude_command(exe: str, *, model: str, effort: str, session_id: str, budget: float,
                   setting_sources: str = "project") -> list[str]:
    tools = ",".join(ALLOWED_TOOLS)
    return [
        exe, "-p",
        "--model", model,
        "--effort", effort,
        "--setting-sources", setting_sources,
        "--strict-mcp-config",
        "--permission-mode", "acceptEdits",
        "--tools", tools,          # what exists
        "--allowedTools", tools,   # what runs without a prompt
        "--output-format", "stream-json", "--verbose", "--include-hook-events",
        "--no-session-persistence",
        "--session-id", session_id,
        "--max-budget-usd", f"{budget:g}",
    ]


def kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, timeout=15, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def kill_all_active() -> None:
    with _active_lock:
        procs = list(_active)
    for proc in procs:
        kill_tree(proc)


@dataclass
class ProcResult:
    returncode: int | None
    timed_out: bool
    wall_ms: float


def run_bounded(cmd: list[str], *, cwd: Path, env: dict[str, str], stdin: str, stdout_path: Path,
                stderr_path: Path, timeout: float) -> ProcResult:
    """Run cmd with output going to files, killing the whole tree at the deadline.

    Files, not pipes: a grandchild that outlives its parent would hold a pipe open forever.
    """
    stdin_path = stdout_path.with_name(stdout_path.name + ".stdin")
    stdin_path.write_text(stdin, encoding="utf-8", newline="")
    group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
             else {"start_new_session": True})
    try:
        with stdin_path.open("rb") as fin, stdout_path.open("wb") as out, stderr_path.open("wb") as err:
            start = time.perf_counter()
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=fin, stdout=out, stderr=err, **group)
            with _active_lock:
                _active.add(proc)
            timed_out = False
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                kill_tree(proc)
            finally:
                with _active_lock:
                    _active.discard(proc)
            wall_ms = (time.perf_counter() - start) * 1000
    finally:
        stdin_path.unlink(missing_ok=True)
    return ProcResult(proc.returncode, timed_out, wall_ms)
