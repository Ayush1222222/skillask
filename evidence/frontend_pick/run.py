"""Make one web page per prompt option with Claude Haiku. Run with the v1 .venv.

    run.py pilot                 one throwaway page per option, to measure cost and time
    run.py main --reps 2         3 briefs x 10 options x reps, in balanced random blocks

Pages go to pages/<phase>/<brief>/<rep>/<option>/index.html and every run to results.json.
Exit code 3 means it stopped early (money or usage limit); run the same command again to resume.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "benchmarks"))
from bench_proc import claude_command, find_claude, run_bounded  # noqa: E402
from bench_stream import parse_stream, usage_of  # noqa: E402
from eval_e2e import Budget, experiment_env, infra_failure  # noqa: E402

KEY_LIMIT = 7.0  # the most the backup API key may ever be charged, over all phases
LIMIT, CAP, TIMEOUT, SEED, EFFORT = 10.0, 0.15, 120, 20261229, "medium"
TOOLS = "Read,Write,Edit,Glob,Grep"
SKILLS = ("weak", "strong", "anthropic", "uiux", "impeccable", "taste", "hallmark")
ARMS = ("simple", "large", *SKILLS, "agent")  # agent = strong skill, then a second call that looks and fixes
BRIEFS = {"pilot": ("pilot",), "main": ("bakery", "software", "museum"), "complex": ("trip", "orders", "pottery")}
PY = HERE / ".venv" / "Scripts" / "python.exe"
NOTE = ("Follow the instructions of this skill for the request below. If they conflict with the request, the request "
        "wins. Scripts it mentions are not available here.")
REVIEW = """Another designer built index.html in this folder for the request below. review/desktop.png and review/phone.png show how it looks now.

Look at both pictures, then read index.html. As a demanding design director, find what most makes it look generic, unbalanced, cramped, empty, hard to read or broken, on desktop and on phone. Then fix those things directly in index.html, keeping what already works. Don't add facts that aren't in the request. Change only index.html, and finish now without asking anything.

# Request

"""


def prompt_for(brief: str, arm: str, ws: Path) -> str:
    folder = HERE / "briefs" / brief
    if arm in ("simple", "large"):
        return (folder / f"{arm}.txt").read_text(encoding="utf-8")
    source = HERE / "skills" / ("strong" if arm == "agent" else arm)
    body = (source / "SKILL.md").read_text(encoding="utf-8").split("\n---", 1)[1].strip()
    note = NOTE
    for sub in ("references", "reference"):
        if (source / sub).is_dir():
            shutil.copytree(source / sub, ws / "skill" / sub)
            note += " The skill's own files are in the folder skill/."
    return f"{note}\n\n<skill>\n{body}\n</skill>\n\n# Request\n\n{(folder / 'simple.txt').read_text(encoding='utf-8')}"


class Runner:
    def __init__(self, phase: str, key_file: Path | None = None):
        self.key, self.on_key = {}, threading.Event()
        if key_file:  # held in memory for the child process only; never printed or saved
            for line in key_file.read_text(encoding="utf-8-sig").splitlines():
                name, _, value = line.strip().removeprefix("export ").partition("=")
                if name.strip() == "ANTHROPIC_API_KEY":
                    self.key = {"ANTHROPIC_API_KEY": value.strip().strip("\"'")}
            if not self.key:
                sys.exit("no ANTHROPIC_API_KEY in the key file")
        self.phase, self.lock, self.stop = phase, threading.Lock(), threading.Event()
        self.path = HERE / ("results_complex.json" if phase == "complex" else "results.json")
        self.runs = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []
        others = [HERE.parent / "skill_pick" / "results.json", *(p for p in HERE.glob("results*.json") if p != self.path)]
        every = self.runs + [r for p in others for r in json.loads(p.read_text(encoding="utf-8"))]
        self.budget = Budget(LIMIT, sum(r["charged_usd"] for r in every))
        self.key_budget = Budget(KEY_LIMIT, sum(c["charged_usd"] for r in every for c in r.get("calls", []) if c.get("billing") == "key"))
        self.exe = find_claude()

    def call(self, prompt: str, ws: Path, logs: Path) -> dict:
        """One Claude call on the plan. If the plan's limit is reached, the same call again on the backup key."""
        if not self.on_key.is_set():
            got = self.send(prompt, ws, logs, {}) | {"billing": "plan"}
            if not got["infra"] or not self.key:
                return got
            self.on_key.set()
            print(f"plan unavailable ({got['infra']}): switching to the backup key", flush=True)
            logs = logs.with_name(logs.name + "k")
        if not self.key_budget.reserve(CAP):
            self.stop.set()
            return {"status": "infra", "infra": "key limit reached", "wall_s": 0, "charged_usd": 0.0, "billing": "key", "skill_files_read": 0}
        cost = CAP
        try:
            got = self.send(prompt, ws, logs, self.key) | {"billing": "key"}
            cost = got["charged_usd"]
            return got
        finally:
            self.key_budget.settle(CAP, cost)

    def send(self, prompt: str, ws: Path, logs: Path, auth: dict[str, str]) -> dict:
        cmd = claude_command(self.exe, model="haiku", effort=EFFORT, session_id=str(uuid.uuid4()), budget=CAP)
        for flag in ("--tools", "--allowedTools"):
            cmd[cmd.index(flag) + 1] = TOOLS
        logs.mkdir()
        proc = run_bounded(cmd, cwd=ws, env=experiment_env(**auth), stdin=prompt, stdout_path=logs / "out",
                           stderr_path=logs / "err", timeout=TIMEOUT)
        stream = parse_stream(logs / "out")
        usage = usage_of(stream) or {}
        cost = usage.get("cost_usd")
        subtype = (stream.result or {}).get("subtype")
        infra = infra_failure(stream, (logs / "err").read_text(encoding="utf-8", errors="replace"))
        return {"status": "infra" if infra else "timeout" if proc.timed_out else "ok" if subtype == "success" else str(subtype),
                "infra": infra, "wall_s": round(proc.wall_ms / 1000, 1), "cost_known": cost is not None,
                "charged_usd": float(cost) if cost is not None else CAP, "usage": usage,
                "model": (stream.init or {}).get("model"),
                "skill_files_read": sum(u["name"] == "Read" and "skill" in str(u["input"]) for u in stream.tool_uses)}

    def one(self, job: tuple[str, int, str]) -> None:
        brief, rep, arm = job
        key = f"{self.phase}/{brief}/r{rep}/{arm}"
        if self.stop.is_set() or any(r["key"] == key and r["status"] != "infra" for r in self.runs):
            return
        hold = CAP * (2 if arm == "agent" else 1)
        if not self.budget.reserve(hold):
            self.stop.set()
            return
        calls: list[dict] = []
        root = Path(tempfile.mkdtemp(prefix="page-"))
        try:
            ws = root / "ws"
            ws.mkdir()
            calls.append(self.call(prompt_for(brief, arm, ws), ws, root / "logs1"))
            page = ws / "index.html"
            if arm == "agent" and calls[0]["status"] == "ok" and page.exists():
                subprocess.run([str(PY), str(HERE / "check.py"), "--shots", str(page), str(ws / "review")], check=True,
                               capture_output=True, timeout=90)
                text = (HERE / "briefs" / brief / "simple.txt").read_text(encoding="utf-8")
                calls.append(self.call(REVIEW + text, ws, root / "logs2"))
            out = HERE / "pages" / self.phase / brief / str(rep) / arm
            if page.exists() and not any(c["infra"] for c in calls):
                out.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(page, out / "index.html")
            made = page.exists()
        finally:
            self.budget.settle(hold, sum(c["charged_usd"] for c in calls) if calls else hold)
            shutil.rmtree(root, ignore_errors=True)
        status = next((c["status"] for c in calls if c["status"] != "ok"), "ok")
        record = {"key": key, "phase": self.phase, "brief": brief, "rep": rep, "arm": arm, "status": status, "page": made,
                  "charged_usd": sum(c["charged_usd"] for c in calls), "wall_s": sum(c["wall_s"] for c in calls), "calls": calls}
        with self.lock:
            self.runs.append(record)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.runs, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        print(f"{key}: {status} page={made} {[c['wall_s'] for c in calls]}s ${record['charged_usd']:.4f} "
              f"read={calls[0]['skill_files_read']} total ${self.budget.spent:.3f}", flush=True)
        if status == "infra":
            self.stop.set()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("phase", choices=tuple(BRIEFS))
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--key-file", type=Path, help="a .env file whose ANTHROPIC_API_KEY takes over if the plan's limit is reached")
    p.add_argument("--workers", type=int, default=5)
    args = p.parse_args()
    runner, rng, jobs = Runner(args.phase, args.key_file), random.Random(SEED), []
    for rep in range(1, args.reps + 1):
        for brief in BRIEFS[args.phase]:
            block = [(brief, rep, a) for a in ARMS]
            rng.shuffle(block)
            jobs += block
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(runner.one, jobs))
    print(f"spent ${runner.budget.spent:.4f} of ${LIMIT}, on the key ${runner.key_budget.spent:.4f} of ${KEY_LIMIT}" + (" STOPPED EARLY" if runner.stop.is_set() else ""))
    return 3 if runner.stop.is_set() else 0


if __name__ == "__main__":
    sys.exit(main())
