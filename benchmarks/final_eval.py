"""The single command behind FINAL_PROOF_REPORT.md.

    python benchmarks/final_eval.py                 # everything; finished work is kept, so it can be repeated
    python benchmarks/final_eval.py --skip-live     # no model calls: routing, latency, checks, report
    python benchmarks/final_eval.py --report-only   # rebuild the report from the saved results
    python benchmarks/final_eval.py --dry-run       # show the plan and check that everything is ready

Order: freeze check, Eval A, latency (alone, it needs an idle machine), Haiku runs, checks, headline judge,
cross-check judge, Sonnet replication, checks, replication judge, report. One $5 cap covers all of it. Agent runs
and judges resume and never repeat finished work. If the usage window or the budget stops a Claude step, the later
Claude steps wait for the next call of this command, so that the order holds.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_common as common  # noqa: E402
import eval_report  # noqa: E402
from bench_proc import kill_tree  # noqa: E402

HOUR = 3600


def steps(workers: int) -> list[tuple[str, list[str], float, str]]:
    """(title, script and arguments, timeout in seconds, kind: offline | claude | gemini | checks)."""
    e2e = ["eval_e2e.py", "--workers", str(workers), "--resume", "--phase"]
    return [
        ("Skill libraries", ["eval_library.py"], 2 * HOUR, "offline"),
        ("Eval A: routing accuracy", ["eval_routing.py"], 4 * HOUR, "offline"),
        ("Router latency", ["eval_routing.py", "--latency"], 3 * HOUR, "offline"),
        ("Eval B: Haiku, primary", [*e2e, "primary"], 5 * HOUR, "claude"),
        ("Evaluator 1 on the primary runs", ["eval_checks.py"], 2 * HOUR, "checks"),
        ("Evaluator 2: headline judge", ["eval_judge.py", "--role", "headline"], 2 * HOUR, "claude"),
        ("Evaluator 2: cross-check", ["eval_judge.py", "--role", "crosscheck"], 2 * HOUR, "gemini"),
        ("Eval B: Sonnet, replication", [*e2e, "replication"], 3 * HOUR, "claude"),
        ("Evaluator 1 on the replication runs", ["eval_checks.py"], 2 * HOUR, "checks"),
        ("Evaluator 2: replication pairs", ["eval_judge.py", "--role", "replication"], 2 * HOUR, "claude"),
    ]


def run_step(command: list[str], timeout: float) -> int | None:
    """Exit code, or None after a timeout. Output goes straight to the terminal."""
    proc = subprocess.Popen([sys.executable, *command], cwd=common.ROOT)
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        return None
    except BaseException:
        kill_tree(proc)
        raise


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--skip-live", action="store_true", help="no Claude or judge calls; saved ones are still checked")
    mode.add_argument("--report-only", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    p.add_argument("--workers", type=int, default=3, help="Eval B prompts run at once")
    args = p.parse_args(argv)

    if args.report_only:
        return eval_report.main([])
    if args.dry_run:
        for title, command, timeout, kind in steps(args.workers):
            print(f"{title}{' (model calls)' if kind in ('claude', 'gemini') else ''}: python benchmarks/{' '.join(command)}  [limit {timeout / HOUR:g} h]", flush=True)
        codes = [run_step([str(common.BENCH / name), "--dry-run"], 600) for name in ("eval_routing.py", "eval_e2e.py")]
        return 0 if codes == [0, 0] else 1
    try:
        common.verify_freeze()
    except common.FreezeError as error:
        print(error, file=sys.stderr)
        return 1
    failed: list[str] = []
    blocked = ""
    for title, command, timeout, kind in steps(args.workers):
        if kind in ("claude", "gemini") and args.skip_live:
            print(f"\n== {title}: skipped")
            continue
        if kind == "claude" and blocked:
            failed.append(f"{title}: not started, because \"{blocked}\" did not finish")
            continue
        if kind in ("checks", "gemini") and not (common.BENCH / eval_report.FILES["e2e"]).exists():
            print(f"\n== {title}: skipped, there are no Eval B results")
            continue
        print(f"\n== {title}", flush=True)
        code = run_step([str(common.BENCH / command[0]), *command[1:]], timeout)
        if code == 2 and command[0] == "eval_judge.py":  # some replies were unusable; the rest is cached
            code = run_step([str(common.BENCH / command[0]), *command[1:]], timeout)
        if code != 0:
            failed.append(f"{title}: {'timed out' if code is None else f'exit code {code}'}")
            print(failed[-1], file=sys.stderr)
            if kind == "claude" and code != 2:
                blocked = title
    print("\n== Report", flush=True)
    code = eval_report.main([])
    for line in failed:  # the report shows missing parts as missing; say so here as well
        print(f"INCOMPLETE: {line}", file=sys.stderr)
    return 1 if failed or code else 0


if __name__ == "__main__":
    raise SystemExit(main())
