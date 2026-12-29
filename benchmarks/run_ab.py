"""Vanilla Claude Code (30 installed skills) against SkillGate (hooks, no skills).

    python benchmarks/run_ab.py --dry-run     # plan and commands only, no model calls
    python benchmarks/run_ab.py               # first 3 tasks (2 positive, 1 negative)
    python benchmarks/run_ab.py --all         # all 8 tasks
    python benchmarks/run_ab.py --report-only # re-render PROOF_REPORT.md from results.json

Each finished run is saved under <out-dir>/runs/<timestamp>/. results.json and PROOF_REPORT.md
in the output directory are replaced only when the whole benchmark has finished.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import bench_arms as arms  # noqa: E402
import bench_latency  # noqa: E402
import bench_report  # noqa: E402
import bench_score as score  # noqa: E402
from bench_proc import (ALLOWED_TOOLS, child_env, claude_command, find_claude, kill_all_active,  # noqa: E402
                        run_bounded)
from bench_stream import parse_stream  # noqa: E402
from bench_tasks import TASKS, Task, select_tasks  # noqa: E402

MAX_TIMEOUT = 120
EFFORT = "low"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def router_settings() -> dict:
    """Effective router modes. Reads only these two names from .env, never the keys next to them."""
    names = {"embeddings": "SKILLGATE_EMBEDDINGS", "reranker": "SKILLGATE_RERANKER"}
    home = Path(os.environ.get("SKILLGATE_HOME") or REPO)
    from_file = {}
    if (home / ".env").exists():
        for line in (home / ".env").read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() in names.values():
                from_file[key.strip()] = value.split("#")[0].strip().strip("\"'")
    return {k: os.environ.get(n) or from_file.get(n) or "off" for k, n in names.items()}


def registry_dir() -> Path:
    home = Path(os.environ.get("SKILLGATE_HOME") or REPO)
    return Path(os.environ.get("SKILLGATE_REGISTRY") or home / "registry" / "skills")


def preflight(exe: str | None, tasks: list[Task]) -> tuple[list, list[str]]:
    problems, skills = [], []
    if not exe:
        problems.append("claude is not on PATH")
    try:
        skills = arms.read_registry(registry_dir())
    except Exception as exc:  # any malformed skill file blocks the benchmark
        problems.append(f"registry unreadable: {exc}")
    if len(skills) != arms.EXPECTED_SKILL_COUNT:
        problems.append(f"registry has {len(skills)} skills, expected {arms.EXPECTED_SKILL_COUNT}")
    by_id = {s.id: s for s in skills}
    for task in tasks:
        if task.positive and not (task.expected_skill in by_id and by_id[task.expected_skill].rules):
            problems.append(f"{task.id}: skill {task.expected_skill} is missing or has no rules")
    try:
        from skillgate.verifier import check_file  # noqa: F401
    except Exception as exc:
        problems.append(f"skillgate.verifier unavailable: {exc}")
    with tempfile.TemporaryDirectory(prefix="sgbench-") as tmp:
        ws = Path(tmp).resolve() / "ws"
        ws.mkdir()
        for path in arms.leaking_instructions(ws):
            problems.append(f"{path} would leak into the workspaces")
        try:
            arms.install_arm_b(ws, child_env(SKILLGATE_LOG_DIR=tmp, SKILLGATE_STATE_DIR=tmp))
        except Exception as exc:
            problems.append(str(exc))
    return skills, problems


class Bench:
    def __init__(self, args, exe: str, tasks: list[Task], skills: list, run_dir: Path):
        from skillgate.verifier import check_file

        self.args, self.exe, self.tasks, self.run_dir = args, exe, tasks, run_dir
        self.skills = {s.id: s for s in skills}
        self.tokens = arms.registry_tokens(skills)
        self.check_file = check_file
        self.lock = threading.Lock()
        version = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30, env=child_env())
        self.results: dict = {
            "meta": {
                "started_at": now(), "finished_at": None, "model": args.model, "effort": EFFORT,
                "claude_version": version.stdout.strip(), "python": platform.python_version(),
                "platform": f"{platform.system()} {platform.release()}", "allowed_tools": list(ALLOWED_TOOLS),
                "tasks": [{"id": t.id, "prompt": t.prompt, "expected_skill": t.expected_skill} for t in tasks],
                "reps": args.runs, "timeout_s": args.timeout, "budget_usd": args.max_budget_usd,
                "workers": args.workers, "arms": args.arm, "router": router_settings(),
                "registry": {"skills": len(skills), "digest": arms.registry_digest(registry_dir()), **self.tokens},
            },
            "runs": [], "latency": None,
        }

    def save(self) -> None:
        write_atomic(self.run_dir / "results.json", json.dumps(self.results, indent=2, ensure_ascii=False) + "\n")

    def run_one(self, task: Task, rep: int, arm: str, position: int) -> dict:
        save_to = self.run_dir / f"{task.id}-r{rep}-{arm}"
        save_to.mkdir(parents=True)
        session = str(uuid.uuid4())
        record = {"task": task.id, "rep": rep, "arm": arm, "order_in_pair": position,
                  "expected_skill": task.expected_skill, "session_id": session, "started_at": now()}
        # Outside the repository, so its CLAUDE.md and .claude/ cannot reach either arm.
        # One log folder per run: hook_errors.log carries no session id to join on.
        env = child_env(SKILLGATE_LOG_DIR=str(save_to / "logs"), SKILLGATE_STATE_DIR=str(save_to / "state"))
        root = Path(tempfile.mkdtemp(prefix="sgbench-")).resolve()
        ws = root / "project"
        try:
            arms.seed_workspace(ws, task)
            if arm == "A":
                arms.install_arm_a(ws, list(self.skills.values()))
            else:
                arms.install_arm_b(ws, env)
            before = score.snapshot(ws)
            proc = run_bounded(
                claude_command(self.exe, model=self.args.model, effort=EFFORT, session_id=session,
                               budget=self.args.max_budget_usd),
                cwd=ws, env=env, stdin=task.prompt, stdout_path=save_to / "stream.jsonl",
                stderr_path=save_to / "stderr.txt", timeout=self.args.timeout)
            record |= score.score_run(
                arm=arm, task=task, proc=proc, stream=parse_stream(save_to / "stream.jsonl"), ws=ws, before=before,
                log_dir=save_to / "logs", skills=self.skills,
                listing_tokens=self.tokens["listing_tokens_est"], check_file=self.check_file, save_to=save_to)
        except Exception as exc:  # one broken run must not lose the others; it is recorded as an error
            record |= failed_record(f"harness: {type(exc).__name__}: {exc}")
        finally:
            shutil.rmtree(root, ignore_errors=True)
        with self.lock:
            self.results["runs"].append(record)
            order = {t.id: i for i, t in enumerate(TASKS)}
            self.results["runs"].sort(key=lambda r: (order[r["task"]], r["rep"], r["arm"]))
            self.save()
            print(f"  {task.id} r{rep} {arm}: {record['status']} {record['status_detail']} "
                  f"skills={record['activation']['skills']} {record['wall_ms'] / 1000:.0f}s", flush=True)
        return record

    def run_pair(self, index: int, task: Task, rep: int) -> None:
        """One pair stays on one worker, so 'which arm went first' is well defined."""
        for position, arm in enumerate(pair_order(index, self.args.arm), 1):
            self.run_one(task, rep, arm, position)

    def run_all(self) -> None:
        jobs = [(task, rep) for rep in range(1, self.args.runs + 1) for task in self.tasks]
        pool = ThreadPoolExecutor(max_workers=self.args.workers)
        try:
            for future in as_completed([pool.submit(self.run_pair, i, *job) for i, job in enumerate(jobs)]):
                future.result()
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            kill_all_active()
            raise
        pool.shutdown()


def pair_order(index: int, which: str) -> str:
    order = "AB" if index % 2 == 0 else "BA"
    return order if which == "both" else which


def failed_record(detail: str) -> dict:
    return {
        "status": "error", "status_detail": score._redact(detail)[:400], "wall_ms": 0, "model": None, "tools": [],
        "listed_registry_skills": 0,
        "activation": {"skills": [], "correct": False, "wrong_skills": [], "builtin_skills": [],
                       "failed_skill_calls": []},
        "violations": {"state": "excluded"}, "changed_files": [], "writes_outside_workspace": 0, "usage": None,
        "skill_overhead": {"listing_est": 0, "loaded_est": 0, "feedback_est": 0, "total_est": 0}, "stop_blocks": 0,
        "hook_failures": 0,
        "permission_denials": [], "answer": "",
    }


def publish(results: dict, out_dir: Path) -> None:
    write_atomic(out_dir / "results.json", json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    write_atomic(out_dir / "PROOF_REPORT.md", bench_report.render(results))


def print_plan(args, exe: str | None, tasks: list[Task], problems: list[str]) -> None:
    calls = len(tasks) * args.runs * (2 if args.arm == "both" else 1)
    print(f"{len(tasks)} tasks x {args.runs} repetition(s), arms: {args.arm} = {calls} claude calls")
    print(f"Upper bounds: {args.timeout} s and ${args.max_budget_usd:g} per call, "
          f"${calls * args.max_budget_usd:.2f} in total\n")
    index = 0
    for rep in range(1, args.runs + 1):
        for task in tasks:
            print(f"[{task.id} r{rep}] order {' then '.join(pair_order(index, args.arm))}, "
                  f"expects {task.expected_skill or 'no skill'}, seeds: {', '.join(task.seeds) or 'none'}")
            print(f"  prompt: {task.prompt}")
            index += 1
    command = claude_command(exe or "claude", model=args.model, effort=EFFORT, session_id="<new uuid>",
                             budget=args.max_budget_usd)
    print("\nBoth arms run this in a fresh temp workspace, with the prompt on stdin:\n  " + subprocess.list2cmdline(command))
    print("Arm A setup: 30 skills written to .claude/skills/<id>/SKILL.md, no hooks")
    print("Arm B setup: python -m skillgate.cli install --project <workspace>, no skills")
    if not args.skip_latency:
        print(f"Then {args.latency_runs} timed router hook processes (no Claude calls)")
    print("\nPreflight: " + ("ready" if not problems else "a live run would stop because:"))
    for problem in problems:
        print(f"  - {problem}")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="SkillGate A/B benchmark (see the module docstring).")
    p.add_argument("--limit", type=int, default=3, help="first N tasks (default 3)")
    p.add_argument("--all", action="store_true", help="all 8 tasks")
    p.add_argument("--task", action="append", metavar="ID", help="run this task; repeatable, overrides --limit")
    p.add_argument("--runs", type=int, default=1, help="repetitions of each task (default 1)")
    p.add_argument("--model", default="haiku")
    p.add_argument("--timeout", type=int, default=MAX_TIMEOUT, help=f"seconds per call, at most {MAX_TIMEOUT}")
    p.add_argument("--max-budget-usd", type=float, default=0.25, help="per call (default 0.25)")
    p.add_argument("--workers", type=int, default=2, help="task pairs run at once (default 2)")
    p.add_argument("--arm", choices=("both", "A", "B"), default="both",
                   help="a single arm is for debugging and never replaces the published report")
    p.add_argument("--latency-runs", type=int, default=32, help="timed hook processes, at least 30")
    p.add_argument("--skip-latency", action="store_true")
    p.add_argument("--out-dir", type=Path, default=HERE, help="where results.json and PROOF_REPORT.md go")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--report-only", action="store_true", help="re-render the report from results.json")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= len(TASKS):
        p.error(f"--limit must be 1 to {len(TASKS)}")
    if not 1 <= args.timeout <= MAX_TIMEOUT:
        p.error(f"--timeout must be 1 to {MAX_TIMEOUT}")
    if args.runs < 1 or args.workers < 1 or args.max_budget_usd <= 0:
        p.error("--runs, --workers and --max-budget-usd must be positive")
    if args.latency_runs < 30:
        p.error("--latency-runs must be at least 30")
    try:
        args.tasks = select_tasks(len(TASKS) if args.all else args.limit, args.task)
    except ValueError as exc:
        p.error(str(exc))
    return args


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    out_dir = args.out_dir.resolve()

    if args.report_only:
        source = out_dir / "results.json"
        if not source.exists():
            print(f"{source} does not exist; run the benchmark first", file=sys.stderr)
            return 1
        results = json.loads(source.read_text(encoding="utf-8"))
        write_atomic(out_dir / "PROOF_REPORT.md", bench_report.render(results))
        print(bench_report.console_table(results))
        return 0

    exe = find_claude()
    skills, problems = preflight(exe, args.tasks)
    if args.dry_run:
        print_plan(args, exe, args.tasks, problems)
        return 0
    if problems:
        print("Cannot run:\n" + "\n".join(f"  - {p}" for p in problems), file=sys.stderr)
        return 1

    run_dir = out_dir / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True)
    bench = Bench(args, exe, args.tasks, skills, run_dir)
    print(f"Saving runs to {run_dir}")
    try:
        bench.run_all()
        if not args.skip_latency:
            print(f"Timing {args.latency_runs} router hook processes")
            with tempfile.TemporaryDirectory(prefix="sgbench-lat-", ignore_cleanup_errors=True) as tmp:
                bench.results["latency"] = bench_latency.measure(Path(tmp).resolve(), args.latency_runs)
    except KeyboardInterrupt:
        bench.save()
        print(f"\nStopped. Partial results are in {run_dir}; the published report was not changed.", file=sys.stderr)
        return 130
    bench.results["meta"]["finished_at"] = now()
    bench.save()
    if args.arm != "both":
        print(f"Single-arm run: results are only in {run_dir}")
        return 0
    publish(bench.results, out_dir)
    print("\n" + bench_report.console_table(bench.results))
    print(f"\nWrote {out_dir / 'results.json'} and {out_dir / 'PROOF_REPORT.md'}")
    # Finishing is not the same as measuring: tell scripts when nothing completed.
    return 0 if any(r["status"] == "ok" for r in bench.results["runs"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
