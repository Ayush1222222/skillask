"""Time the installed UserPromptSubmit hook as fresh processes. Makes no Claude calls."""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from bench_arms import hook_commands, install_arm_b, seed_workspace
from bench_proc import child_env, run_bounded
from bench_score import read_routes
from bench_tasks import TASKS


def percentile(values: list[float], q: float) -> float | None:
    """Linear interpolation between closest ranks."""
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (pos - low), 1)


def spread(values: list[float]) -> dict:
    return {"n": len(values), "p50": percentile(values, 0.5), "p95": percentile(values, 0.95),
            "min": round(min(values), 1) if values else None, "max": round(max(values), 1) if values else None}


def split_command(hook: dict) -> list[str]:
    """Exec form (command plus args) is used as is. A shell string is split on spaces outside double
    quotes, leaving Windows backslashes alone."""
    if hook.get("args") is not None:
        return [hook["command"], *map(str, hook["args"])]
    return [q or bare for q, bare in re.findall(r'"([^"]*)"|(\S+)', hook["command"])]


def measure(work: Path, invocations: int) -> dict:
    log_dir = work / "logs"
    env = child_env(SKILLGATE_LOG_DIR=str(log_dir), SKILLGATE_STATE_DIR=str(work / "state"),
                    SKILLGATE_CACHE_DIR=str(work / "cache"))  # so the first call really is cold
    spaces = {}
    for task in TASKS:
        ws = work / "ws" / task.id
        seed_workspace(ws, task)
        install_arm_b(ws, env)
        spaces[task.id] = ws
    wall, in_process, failures = [], [], 0
    for i in range(invocations):
        task = TASKS[i % len(TASKS)]
        ws, session = spaces[task.id], str(uuid.uuid4())
        payload = {"session_id": session, "prompt_id": str(uuid.uuid4()), "cwd": str(ws),
                   "hook_event_name": "UserPromptSubmit", "prompt": task.prompt}
        cmd = split_command(hook_commands(ws, "UserPromptSubmit")[0])
        run = run_bounded(cmd, cwd=ws, env=env, stdin=json.dumps(payload), stdout_path=work / "hook.out",
                          stderr_path=work / "hook.err", timeout=20)
        rows = read_routes(log_dir, session)
        # A hook that fails open quickly is not a fast routing decision.
        if run.timed_out or run.returncode != 0 or not rows:
            failures += 1
            continue
        wall.append(run.wall_ms)
        in_process.append(float(rows[-1]["latency_ms"]))
    return {"invocations": invocations, "failures": failures,
            "negative_prompts": sum(not TASKS[i % len(TASKS)].positive for i in range(invocations)),
            "first_call_ms": round(wall[0], 1) if wall else None,
            "process_wall_ms": spread(wall), "in_process_ms": spread(in_process)}
