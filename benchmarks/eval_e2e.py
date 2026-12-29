"""Eval B: vanilla Claude Code (A), SkillGate router only (B) and full SkillGate (C) on the frozen e2e prompts.

    python benchmarks/eval_e2e.py --dry-run     # plan, budget and preflight; no model calls
    python benchmarks/eval_e2e.py --phase primary               # haiku, 12 prompts x 2
    python benchmarks/eval_e2e.py --phase replication --resume  # sonnet, 8 positives x 1, after the judging
    python benchmarks/eval_e2e.py --resume      # keep every finished run, start only the missing ones

Results go to eval_e2e_results.json, complete outputs to eval_e2e_outputs.json, raw streams to runs/ (gitignored).
A finished run is never repeated because of its outcome. Only infrastructure failures are, once, and logged.
"""
from __future__ import annotations

import argparse
import itertools
import json
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_arms as arms  # noqa: E402
import bench_score as score  # noqa: E402
import eval_common as common  # noqa: E402
from bench_proc import ALLOWED_TOOLS, child_env, claude_command, find_claude, kill_all_active, run_bounded  # noqa: E402
from bench_stream import Stream, parse_stream, usage_of  # noqa: E402
from bench_tasks import TASKS, Task  # noqa: E402

RESULTS_NAME, OUTPUTS_NAME = "eval_e2e_results.json", "eval_e2e_outputs.json"
JUDGE_CACHE = "eval_judge_cache.json"
ARMS = "ABC"
TIMEOUT = 120
TOTAL_BUDGET = 5.0
JUDGE_RESERVE = 1.5  # kept back during the primary phase for the headline judge
# (phase, model, runs per prompt, hard cap per call in USD, positives only). The cap is also what an in-flight run
# reserves.
PHASES = (("primary", "haiku", 2, 0.05, False), ("replication", "sonnet", 1, 0.25, True))
# Claude Code drops skill descriptions once the listing passes 1% of the context window. Arm A must keep all
# 30, so the same generous limit is set in every arm.
LISTING_CHARS = 60_000
HOOK_EVENTS = {"A": set(), "B": {"UserPromptSubmit"}, "C": {"UserPromptSubmit", "PostToolUse", "Stop"}}
ENFORCEMENT = re.compile(r"checked against its rules|errors must be fixed", re.I)
FINAL = {"ok", "timeout", "budget", "error", "invalid", "infra_error"}

_INFRA = re.compile(r"rate.?limit|usage limit|hit your [\w -]*limit|too many requests|overloaded|service unavailable|"
                    r"\b(429|500|502|503|504|529)\b|ECONN\w+|ENOTFOUND|ETIMEDOUT|EAI_AGAIN|fetch failed|"
                    r"connection (error|reset|refused)|unable to connect|socket hang up", re.I)
_SECRET = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|CREDENTIALS?)$", re.I)
_AUTH = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def guard(meta: dict, out_dir: Path) -> None:
    """Real results need an intact freeze; fixture results must stay out of benchmarks/."""
    if meta.get("fixture"):
        if out_dir.resolve() == common.BENCH.resolve():
            raise common.FreezeError("fixture results must not be written into benchmarks/")
        return
    frozen = common.verify_freeze()
    if meta.get("suite_sha256") not in (None, frozen["suite_sha256"]):
        raise common.FreezeError("the results were made with a different suite")


# --- plan --------------------------------------------------------------------------------------

def arm_order(position: int, rep: int, seed: int = common.SEED) -> str:
    """All six orders in a seeded sequence. A prompt's second run starts half a cycle later."""
    orders = ["".join(p) for p in itertools.permutations(ARMS)]
    random.Random(seed).shuffle(orders)
    return orders[(position + 3 * (rep - 1)) % len(orders)]


def triples(tasks: list[dict], reps: int, seed: int = common.SEED) -> list[tuple[dict, int, str]]:
    """(task, rep, arm order). Shuffled, so an exhausted budget does not always cost the same prompts."""
    plan = [(t, rep, arm_order(i, rep, seed)) for rep in range(1, reps + 1) for i, t in enumerate(tasks)]
    keyed = random.Random(seed + 1)
    return sorted(plan, key=lambda item: (item[1], keyed.random()))


def phase_tasks(phase: dict, tasks: list[dict]) -> list[dict]:
    return [t for t in tasks if t["gold"] or not phase.get("positives_only")]


def run_key(model: str, task: str, rep: int, arm: str) -> str:
    return f"{model}/{task}/r{rep}/{arm}"


def fixture_tasks(ids: list[str]) -> list[dict]:
    """Old prompts, for checking the plumbing only."""
    known = {t.id: t for t in TASKS}
    return [{"id": t.id, "routing_id": None, "kind": "negative" if not t.positive else "edit" if t.seeds else "build",
             "prompt": t.prompt, "gold": [t.expected_skill] if t.positive else [], "seeds": dict(t.seeds),
             "tests": {}, "requires": [], "expect_files": []} for t in (known[i] for i in ids)]


# --- budget ------------------------------------------------------------------------------------

class Budget:
    """Cumulative spend. A triple reserves three caps before it starts, so arms stay balanced."""

    def __init__(self, limit: float, spent: float = 0.0):
        self.limit, self.spent, self.held = limit, spent, 0.0
        self.exhausted = False
        self._changed = threading.Condition()

    def reserve(self, amount: float, *, wait: bool = True) -> bool:
        """False once the money really spent leaves no room. While only in-flight caps are in the way, wait for
        them to settle: runs usually cost far less than their cap. `wait=False` is for a worker that still holds
        a reservation itself, where waiting could deadlock."""
        with self._changed:
            while not self.exhausted:
                if self.spent + self.held + amount <= self.limit + 1e-9:
                    self.held += amount
                    return True
                if not wait:
                    return False
                if self.spent + amount > self.limit + 1e-9:
                    self.exhausted = True  # later, cheaper work must not jump the queue
                    self._changed.notify_all()
                else:
                    self._changed.wait()
            return False

    def settle(self, reserved: float, actual: float) -> None:
        with self._changed:
            self.held -= reserved
            self.spent += actual
            self._changed.notify_all()


# --- scoring one run ---------------------------------------------------------------------------

def hook_replies(stream: Stream, event: str) -> list[dict]:
    """Finished hook runs of one event: {"exit_code", "stdout", "stderr"}."""
    return [{"exit_code": e.get("exit_code"), "stdout": str(e.get("stdout") or e.get("output") or ""),
             "stderr": str(e.get("stderr") or "")}
            for e in stream.hook_events if e.get("subtype") == "hook_response"
            and str(e.get("hook_event") or "").split(":")[0] == event]


def feedback_texts(stream: Stream) -> list[str]:
    """What the PostToolUse and Stop hooks said to the model."""
    texts = list(stream.contexts("PostToolUse"))
    for reply in hook_replies(stream, "PostToolUse"):
        try:
            reason = json.loads(reply["stdout"]).get("reason")
        except (ValueError, AttributeError):
            continue
        if reason:
            texts.append(reason)
    return texts + [r["stderr"] for r in hook_replies(stream, "Stop") if r["exit_code"] == 2]


def infra_failure(stream: Stream, stderr: str) -> str | None:
    """Why this run failed for reasons outside both arms, or None. Every normal run also carries
    rate_limit_event lines with status "allowed", so only an explicit rejection counts."""
    result = stream.result or {}
    failed = not stream.result or result.get("is_error")
    if not failed:
        return None
    if any(e.get("status") == "rejected" for e in stream.rate_limits):
        return "rate limit rejected"
    if "budget" in str(result.get("subtype") or "") or "max_turns" in str(result.get("subtype") or ""):
        return None
    status = result.get("api_error_status")
    if isinstance(status, int) and (status == 429 or status >= 500):
        return f"API status {status}"
    text = str(result.get("result") or "") if stream.result else stderr[-2000:]
    match = _INFRA.search(text)
    return f"matched {match.group(0)!r}" if match else None


def classify(arm: str, proc, stream: Stream, skill_ids: set[str], configured: set[str], routes: list[dict],
             infra: str | None) -> tuple[str, str]:
    """Status and reason. `invalid` means the arm was not the arm we meant to test."""
    if infra:
        return "infra_error", infra
    seen = stream.hooks_seen()
    if configured != HOOK_EVENTS[arm]:
        return "invalid", f"arm {arm} was set up with hooks {sorted(configured)}"
    if stream.init:
        if set(stream.tools) != set(ALLOWED_TOOLS):
            return "invalid", f"tools were {sorted(stream.tools)}"
        listed = skill_ids & set(stream.listed_skills)
        if arm == "A" and listed != skill_ids:
            return "invalid", f"only {len(listed)} of {len(skill_ids)} registry skills listed"
        if arm != "A" and listed:
            return "invalid", f"{len(listed)} registry skills leaked into arm {arm}"
        if seen - HOOK_EVENTS[arm]:
            return "invalid", f"unexpected hooks ran: {sorted(seen - HOOK_EVENTS[arm])}"
        texts = stream.injected_contexts()
        if arm == "B" and any(ENFORCEMENT.search(t) for t in texts):
            return "invalid", "enforcement sentence injected in arm B"
        if arm == "C" and texts and not any(ENFORCEMENT.search(t) for t in texts):
            return "invalid", "no enforcement sentence injected in arm C"
    if proc.timed_out:
        return "timeout", "killed at the deadline"
    if not stream.result:
        return "error", f"no result event (exit {proc.returncode})"
    subtype = str(stream.result.get("subtype") or "")
    if "budget" in subtype:
        return "budget", subtype
    if stream.result.get("is_error") or subtype != "success":
        return "error", score._redact(f"{subtype}: {str(stream.result.get('result') or '')[:300]}")
    if not stream.init:
        return "error", "no init event"
    if arm != "A":
        if "UserPromptSubmit" not in seen:
            return "invalid", f"no UserPromptSubmit hook event in arm {arm}"
        if not routes:  # hooks fail open, so a crashed router would look like a correct "no skill"
            return "error", "the SkillGate hook ran but logged no routing decision"
    if arm == "C":
        wrote = any(u["name"] in ("Write", "Edit") and u["id"] not in stream.tool_errors for u in stream.tool_uses)
        if wrote and "PostToolUse" not in seen:
            return "invalid", "a file was written but no PostToolUse hook ran in arm C"
        if "Stop" not in seen:
            return "invalid", "the run finished but no Stop hook ran in arm C"
    return "ok", ""


def activation(arm: str, gold: list[str], stream: Stream, routes: list[dict], skills: dict) -> dict:
    record: dict = {}
    if arm == "A":
        calls = stream.skill_calls()
        active = [c["skill"] for c in calls if c["ok"] and c["skill"] in skills]
        record["failed_skill_calls"] = [c["skill"] for c in calls if not c["ok"]]
        record["other_skills"] = sorted({c["skill"] for c in calls if c["ok"] and c["skill"] not in skills})
    else:
        contexts = stream.injected_contexts()
        selected = list(dict.fromkeys(s for row in routes for s in row.get("selected_skills") or []))
        # Counted only if the body really reached the model, not because the router chose it.
        active = [s for s in [*selected, *(k for k in skills if k not in selected)]
                  if s in skills and any(score._names_skill(c, skills[s]) for c in contexts)]
        record |= {"routed": selected, "routed_not_injected": [s for s in selected if s not in active],
                   "candidates": [r.get("candidates") for r in routes][:1],
                   "confidence": routes[0].get("confidence") if routes else None}
    active = list(dict.fromkeys(active))
    hit = [g for g in gold if g in active]
    return {"skills": active, "correct": bool(hit) if gold else not active,
            "coverage": len(hit) / len(gold) if gold else None,
            "missed_gold": [g for g in gold if g not in active], "wrong_skills": [s for s in active if s not in gold],
            **record}


def token_overhead(arm: str, active: list[str], stream: Stream, skills: dict, listing: int) -> dict:
    est = arms.est_tokens
    loaded = (sum(est(skills[s].body) for s in active) if arm == "A"
              else sum(est(c) for c in stream.injected_contexts()))
    return {"listing_est": listing if arm == "A" else 0, "injected_est": loaded,
            "feedback_est": sum(est(t) for t in feedback_texts(stream))}


def read_outputs(ws: Path, before: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Complete text of every created or changed file, and the names of binary ones."""
    files, binary = {}, []
    for rel in score.changed_files(before, score.snapshot(ws)):
        data = (ws / rel).read_bytes()
        if b"\0" in data:
            binary.append(rel)
        else:
            files[rel] = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    return files, binary


# --- running -----------------------------------------------------------------------------------

def experiment_env(**extra: str) -> dict[str, str]:
    """The same for every arm: no session state, no unrelated API keys, shipped router settings."""
    env = {k: v for k, v in child_env().items()
           if not k.upper().startswith("SKILLGATE_") and (k.upper() in _AUTH or not _SECRET.search(k))}
    return env | common.router_env() | {"SLASH_COMMAND_TOOL_CHAR_BUDGET": str(LISTING_CHARS), **extra}


def daemon_running() -> bool:
    """A daemon would replace the routing path under test. It has no off switch, so it must not be running.
    (It also declines runs whose log folder differs from its own, as every run here does.)"""
    from skillgate.daemon_client import is_running

    return is_running()


def set_up_arm(arm: str, ws: Path, env: dict[str, str], skills: dict) -> set[str]:
    """Install one arm and return the hook events found in its settings file."""
    if arm == "A":
        arms.install_arm_a(ws, list(skills.values()))
    else:
        arms.install_arm_b(ws, env, extra=("--router-only",) if arm == "B" else ())
    path = ws / ".claude" / "settings.json"
    return set((json.loads(path.read_text(encoding="utf-8")).get("hooks") or {})) if path.exists() else set()


class Paused(Exception):
    """The usage window is exhausted; launching more runs would only produce failures."""


class Evaluation:
    def __init__(self, args, exe: str, tasks: list[dict], skills: list, meta: dict):
        self.args, self.exe, self.tasks = args, exe, tasks
        self.skills = {s.id: s for s in skills}
        self.listing = arms.registry_tokens(skills)["listing_tokens_est"]
        self.out_dir: Path = args.out_dir
        self.raw = args.raw_dir / f"eval_e2e-{datetime.now():%Y%m%d-%H%M%S}"
        self.lock = threading.Lock()
        self.pause = threading.Event()
        self.results = {"meta": meta, "runs": [], "infra_log": [], "not_run": [], "spend": {}}
        self.outputs = {"meta": {"fixture": meta["fixture"], "suite_sha256": meta["suite_sha256"]},
                        "tasks": {t["id"]: t for t in tasks}, "runs": {}}
        self.budget = Budget(0)

    def load(self) -> None:
        results = json.loads((self.out_dir / RESULTS_NAME).read_text(encoding="utf-8"))
        same = ("suite_sha256", "system_sha256", "registry_digest", "phases", "effort", "seed", "claude_version",
                "timeout_s", "listing_char_budget", "fixture", "tasks")
        changed = [k for k in same if results["meta"].get(k) != self.results["meta"].get(k)]
        if changed:
            raise SystemExit(f"cannot resume: these differ from the saved run: {', '.join(changed)}")
        outputs = json.loads((self.out_dir / OUTPUTS_NAME).read_text(encoding="utf-8"))
        self.results["meta"] = results["meta"] | {"resumed_at": [*results["meta"].get("resumed_at", []), now()]}
        # The outputs file is written first, so a run without outputs never happens; checked all the same.
        self.results["runs"] = [r for r in results["runs"] if r["status"] in FINAL and r["key"] in outputs["runs"]]
        self.results["infra_log"] = results["infra_log"]
        self.outputs["runs"] = outputs["runs"]

    def save(self) -> None:
        self.results["runs"].sort(key=lambda r: r["key"])
        done = {r["key"] for r in self.results["runs"]}
        reason = "usage limit" if self.pause.is_set() else "budget" if self.budget.exhausted else "not started"
        self.results["not_run"] = [{"key": k, "reason": reason} for k in self.planned() if k not in done]
        self.results["spend"] = {"runs_usd": round(self.charged(), 6), "limit_usd": self.args.budget,
                                 "judge_reserve_usd": self.args.judge_reserve}
        common.write_json_atomic(self.out_dir / OUTPUTS_NAME, self.outputs)
        common.write_json_atomic(self.out_dir / RESULTS_NAME, self.results)

    def planned(self) -> list[str]:
        return [run_key(p["model"], t["id"], rep, arm) for p in self.results["meta"]["phases"]
                for rep in range(1, p["runs"] + 1) for t in phase_tasks(p, self.tasks) for arm in ARMS]

    def charged(self) -> float:
        """All spend so far, including attempts that were rerun. A run with no reported cost counts at its cap."""
        return sum(r["charged_usd"] for r in self.results["runs"]) + sum(e["charged_usd"] for e in self.results["infra_log"])

    def attempt(self, phase: dict, task: dict, rep: int, arm: str, position: int) -> tuple[dict, dict, Stream]:
        key, session = run_key(phase["model"], task["id"], rep, arm), str(uuid.uuid4())
        save_to = self.raw / f"{key.replace('/', '-')}-{session[:6]}"
        save_to.mkdir(parents=True)
        record = {"key": key, "phase": phase["phase"], "model_alias": phase["model"], "task": task["id"], "rep": rep,
                  "arm": arm, "position": position, "kind": task["kind"], "gold": task["gold"], "started_at": now()}
        env = experiment_env(SKILLGATE_LOG_DIR=str(save_to / "logs"), SKILLGATE_STATE_DIR=str(save_to / "state"),
                             SKILLGATE_CACHE_DIR=str(self.args.raw_dir / "eval_e2e_cache"))
        # Outside the repository, so its CLAUDE.md and .claude/ cannot reach any arm.
        root = Path(tempfile.mkdtemp(prefix="sgeval-")).resolve()
        ws, stream = root / "project", Stream()
        try:
            arms.seed_workspace(ws, Task(task["id"], task["prompt"], None, task["seeds"]))
            configured = set_up_arm(arm, ws, env, self.skills)
            if daemon_running():
                raise RuntimeError("a SkillGate daemon was started during the evaluation")
            before = score.snapshot(ws)
            proc = run_bounded(
                claude_command(self.exe, model=phase["model"], effort=self.args.effort, session_id=session,
                               budget=phase["cap_usd"]),
                cwd=ws, env=env, stdin=task["prompt"], stdout_path=save_to / "stream.jsonl",
                stderr_path=save_to / "stderr.txt", timeout=self.args.timeout)
            stream = parse_stream(save_to / "stream.jsonl")
            stderr = (save_to / "stderr.txt").read_text(encoding="utf-8", errors="replace")
            routes = score.read_routes(save_to / "logs", session)
            status, detail = classify(arm, proc, stream, set(self.skills), configured, routes, infra_failure(stream, stderr))
            files, binary = read_outputs(ws, before)
            active = activation(arm, task["gold"], stream, routes, self.skills)
            resolved = ws.resolve()
            outside = [p for p in stream.written_paths() if not (resolved / p).resolve().is_relative_to(resolved)]
            usage = usage_of(stream)
            stops = hook_replies(stream, "Stop")
            record |= {
                "status": status, "status_detail": detail, "wall_ms": round(proc.wall_ms),
                "model": (stream.init or {}).get("model"), "usage": usage, "activation": active,
                "tokens": token_overhead(arm, active["skills"], stream, self.skills, self.listing),
                "stop_blocks": sum(s["exit_code"] == 2 for s in stops),
                "feedback_messages": len(feedback_texts(stream)),
                "hook_failures": score.hook_failures(stream, save_to / "logs"),
                "hooks_configured": sorted(configured), "hooks_seen": sorted(stream.hooks_seen()),
                "changed_files": sorted(files), "binary_files": binary, "writes_outside_workspace": len(outside),
                "permission_denials": [d.get("tool_name") for d in (stream.result or {}).get("permission_denials") or []],
            }
            home = str(root)
            answer = str((stream.result or {}).get("result") or "")
            for form in (home, home.replace("\\", "/"), home.replace("\\", "\\\\")):
                answer = answer.replace(form, "/workspace")
            output = {"files": files, "answer": score._redact(answer)}
        except Exception as error:  # one broken run must not lose the others
            record |= {"status": "error", "status_detail": score._redact(f"harness: {type(error).__name__}: {error}")[:400],
                       "wall_ms": None, "model": None, "usage": None, "stop_blocks": 0, "feedback_messages": 0,
                       "activation": None, "tokens": None, "hook_failures": 0, "changed_files": []}
            output = {"files": {}, "answer": ""}
        finally:
            shutil.rmtree(root, ignore_errors=True)
        cost = (record["usage"] or {}).get("cost_usd")
        record["cost_known"] = cost is not None
        record["charged_usd"] = float(cost) if cost is not None else phase["cap_usd"]
        return record, output, stream

    def run_arm(self, phase: dict, task: dict, rep: int, arm: str, position: int) -> None:
        """Run one arm on a reservation the caller made; every attempt settles its own."""
        cap = phase["cap_usd"]
        record, output, stream = self.attempt(phase, task, rep, arm, position)
        self.budget.settle(cap, record["charged_usd"])
        if record["status"] == "infra_error" and not self.reruns(record["key"]):  # the one rerun allowed
            self.log_infra(record)
            wait = reset_wait(stream)
            if wait is None or wait > self.args.max_wait:
                self.pause.set()
                raise Paused(record["status_detail"])
            time.sleep(wait)
            if not self.budget.reserve(cap, wait=False):
                return
            record, output, stream = self.attempt(phase, task, rep, arm, position)
            self.budget.settle(cap, record["charged_usd"])
        record["infra_reruns"] = self.reruns(record["key"])
        with self.lock:
            self.results["runs"].append(record)
            self.outputs["runs"][record["key"]] = output
            self.save()
            active = (record["activation"] or {}).get("skills")
            print(f"  {record['key']}: {record['status']} {record['status_detail']} skills={active} "
                  f"{(record['wall_ms'] or 0) / 1000:.0f}s ${record['charged_usd']:.4f} blocks={record['stop_blocks']}", flush=True)
        if record["status"] == "infra_error":
            self.pause.set()
            raise Paused(record["status_detail"])

    def reruns(self, key: str) -> int:
        return sum(e["key"] == key for e in self.results["infra_log"])

    def log_infra(self, record: dict) -> None:
        with self.lock:
            self.results["infra_log"].append({"key": record["key"], "at": now(), "detail": record["status_detail"],
                                              "charged_usd": record["charged_usd"]})
            self.save()
            print(f"  {record['key']}: infrastructure failure ({record['status_detail']}), logged for one rerun", flush=True)

    def run_triple(self, phase: dict, task: dict, rep: int, order: str) -> None:
        """One prompt and run stays on one worker, so the arm order is well defined."""
        with self.lock:
            done = {r["key"] for r in self.results["runs"]}
        todo = [(i, a) for i, a in enumerate(order, 1) if run_key(phase["model"], task["id"], rep, a) not in done]
        cap = phase["cap_usd"]
        if not todo or self.pause.is_set() or not self.budget.reserve(cap * len(todo)):
            return
        if self.pause.is_set():  # the usage window closed while this triple waited
            self.budget.settle(cap * len(todo), 0.0)
            return
        started = 0
        try:
            for position, arm in todo:
                if self.pause.is_set():
                    break
                started += 1
                self.run_arm(phase, task, rep, arm, position)
        except Paused:
            pass
        finally:
            self.budget.settle(cap * (len(todo) - started), 0.0)

    def run_all(self) -> None:
        judged = self.out_dir / JUDGE_CACHE
        paid = sum(e["charged_usd"] for e in json.loads(judged.read_text(encoding="utf-8")).values()) if judged.exists() else 0
        for phase in self.results["meta"]["phases"]:  # strictly one after the other
            if self.args.phase not in ("all", phase["phase"]) and not self.args.model:
                continue
            # The replication comes after the headline judging, so only what the judge really spent counts there.
            kept = paid if phase["phase"] == "replication" else max(self.args.judge_reserve, paid)
            self.budget = Budget(self.args.budget - kept, self.charged())
            pool = ThreadPoolExecutor(max_workers=self.args.workers)
            try:
                jobs = [pool.submit(self.run_triple, phase, *t) for t in triples(phase_tasks(phase, self.tasks), phase["runs"], self.args.seed)]
                for job in as_completed(jobs):
                    job.result()
            except BaseException:
                self.pause.set()
                pool.shutdown(wait=False, cancel_futures=True)
                kill_all_active()
                raise
            pool.shutdown()


def reset_wait(stream: Stream) -> float | None:
    """Seconds until a rejected usage window reopens; a short pause for anything else."""
    rejected = [e for e in stream.rate_limits if e.get("status") == "rejected"]
    if not rejected:
        return 20.0
    at = rejected[-1].get("resetsAt")
    return max(5.0, float(at) - time.time() + 5) if isinstance(at, (int, float)) else None


def preflight(exe: str | None, tasks: list[dict]) -> tuple[list, list[str]]:
    problems: list[str] = []
    skills = arms.read_registry(common.REGISTRY)
    if not exe:
        problems.append("claude is not on PATH")
    if len(skills) != arms.EXPECTED_SKILL_COUNT:
        problems.append(f"registry has {len(skills)} skills, expected {arms.EXPECTED_SKILL_COUNT}")
    by_id = {s.id: s for s in skills}
    problems += [f"{t['id']}: gold {g} is not in the registry" for t in tasks for g in t["gold"] if g not in by_id]
    listing = sum(len(s.listing()) + len(s.id) + 4 for s in skills)
    if listing > LISTING_CHARS or max(len(s.listing()) for s in skills) > 1536:
        problems.append("Claude Code would shorten the skill listing of arm A")
    try:
        from skillgate.verifier import new_violations  # noqa: F401
    except ImportError as error:
        problems.append(f"skillgate.verifier.new_violations is unavailable: {error}")
    if daemon_running():
        problems.append("a SkillGate daemon is running; stop it first (skillgate serve)")
    for arm in "BC":
        with tempfile.TemporaryDirectory(prefix="sgeval-", ignore_cleanup_errors=True) as tmp:
            ws = Path(tmp).resolve() / "project"
            ws.mkdir()
            problems += [f"{p} would leak into every arm" for p in arms.leaking_instructions(ws)] if arm == "B" else []
            try:
                found = set_up_arm(arm, ws, experiment_env(SKILLGATE_LOG_DIR=tmp, SKILLGATE_STATE_DIR=tmp), by_id)
                if found != HOOK_EVENTS[arm]:
                    problems.append(f"arm {arm} installs hooks {sorted(found)}, expected {sorted(HOOK_EVENTS[arm])}")
            except Exception as error:
                problems.append(f"arm {arm}: {error}")
    return skills, problems


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--phase", choices=("primary", "replication", "all"), default="all",
                   help="which phases to run now; the other one stays listed as not run")
    p.add_argument("--model", help="run one phase with this model instead (needs --runs and --cap)")
    p.add_argument("--runs", type=int, help="runs per prompt, with --model")
    p.add_argument("--cap", type=float, help="USD cap per call, with --model")
    p.add_argument("--effort", default="medium")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--timeout", type=int, default=TIMEOUT)
    p.add_argument("--budget", type=float, default=TOTAL_BUDGET, help="total USD, judge included")
    p.add_argument("--judge-reserve", type=float, default=JUDGE_RESERVE, help="USD kept back for the headline judge during the primary phase")
    p.add_argument("--max-wait", type=float, default=600, help="longest pause for a usage limit before stopping")
    p.add_argument("--seed", type=int, default=common.SEED)
    p.add_argument("--out-dir", type=Path, default=common.BENCH)
    p.add_argument("--raw-dir", type=Path, help="streams and logs (default benchmarks/runs)")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--fixture-tasks", metavar="IDS", help="comma-separated bench_tasks ids; needs another --out-dir")
    args = p.parse_args(argv)
    if args.model and not (args.runs and args.cap):
        p.error("--model needs --runs and --cap")
    if not args.model and (args.runs or args.cap):
        p.error("--runs and --cap need --model")
    if not 1 <= args.timeout <= TIMEOUT:
        p.error(f"--timeout must be 1 to {TIMEOUT}")
    if args.workers < 1 or not 0 <= args.judge_reserve < args.budget <= TOTAL_BUDGET:
        p.error(f"--workers must be positive and the budget at most {TOTAL_BUDGET:g}, above the judge reserve")
    args.out_dir = args.out_dir.resolve()
    args.raw_dir = (args.raw_dir or (common.RUNS if not args.fixture_tasks else args.out_dir / "runs")).resolve()
    return args


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    frozen: dict = {}
    try:
        if args.fixture_tasks:
            tasks = fixture_tasks(args.fixture_tasks.split(","))
            guard({"fixture": True}, args.out_dir)
        else:
            frozen = common.verify_freeze()
            tasks = common.load_suite()["e2e"]
    except (common.FreezeError, common.SuiteError) as error:
        print(error, file=sys.stderr)
        return 1
    chosen = PHASES if not args.model else [("custom", args.model, args.runs, args.cap, False)]
    exe = find_claude()
    skills, problems = preflight(exe, tasks)
    version = (subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30, env=child_env()).stdout.strip()
               if exe else None)
    meta = {
        "fixture": bool(args.fixture_tasks), "started_at": now(), "suite_sha256": frozen.get("suite_sha256"),
        "system_sha256": {k: v["sha256"] for k, v in frozen.get("trees", {}).items()} or None,
        "phases": [{"phase": n, "model": m, "runs": r, "cap_usd": c, "positives_only": only}
                   for n, m, r, c, only in chosen],
        "effort": args.effort, "seed": args.seed, "workers": args.workers, "timeout_s": args.timeout,
        "claude_version": version, "python": platform.python_version(), "platform": f"{platform.system()} {platform.release()}",
        "allowed_tools": list(ALLOWED_TOOLS), "router": common.router_settings(),
        "listing_char_budget": LISTING_CHARS, "listing_chars": sum(len(s.listing()) for s in skills),
        "registry_digest": arms.registry_digest(common.REGISTRY), **arms.registry_tokens(skills),
        "tasks": [{k: t[k] for k in ("id", "routing_id", "kind", "prompt", "gold")} for t in tasks],
    }
    run = Evaluation(args, exe or "claude", tasks, skills, meta)
    if args.dry_run:
        worst = sum(p["cap_usd"] * p["runs"] * len(phase_tasks(p, tasks)) * 3 for p in meta["phases"])
        for p in meta["phases"]:
            mine = phase_tasks(p, tasks)
            print(f"{p['phase']}: {p['model']} effort {args.effort}, {len(mine)} prompts x {p['runs']} x 3 arms = "
                  f"{len(mine) * p['runs'] * 3} runs, cap ${p['cap_usd']:g} each")
            for task, rep, order in triples(mine, p["runs"], args.seed):
                print(f"  {task['id']} r{rep} {' then '.join(order)}  gold {', '.join(task['gold']) or 'none'}")
        print(f"Every run at its cap would cost ${worst:.2f}; the primary phase stops launching at "
              f"${args.budget - args.judge_reserve:.2f}, the replication at ${args.budget:.2f} minus the judge's spend")
        print("Preflight: " + ("ready" if not problems else "\n  - ".join(["a live run would stop:", *problems])))
        return 0
    if problems:
        print("Cannot run:\n  - " + "\n  - ".join(problems), file=sys.stderr)
        return 1
    if (args.out_dir / RESULTS_NAME).exists():  # --resume without earlier results is simply a first run
        if not args.resume:
            print(f"{args.out_dir / RESULTS_NAME} exists; use --resume. Finished runs are never replaced.", file=sys.stderr)
            return 1
        run.load()
    try:
        run.run_all()
    except KeyboardInterrupt:
        run.save()
        print("Stopped; continue with --resume", file=sys.stderr)
        return 130
    run.results["meta"]["finished_at"] = now()
    run.save()
    missing = run.results["not_run"]
    print(f"{len(run.results['runs'])} runs saved, {len(missing)} not run, ${run.charged():.3f} spent")
    return 0 if not run.pause.is_set() else 3


if __name__ == "__main__":
    raise SystemExit(main())
