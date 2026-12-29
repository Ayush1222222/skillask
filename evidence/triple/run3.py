"""Make full apps: run3.py <arms,comma> <tasks,comma> <reps> [--workers 5]. Run with the v1 .venv. Resumes by itself."""
import json, random, shutil, sys, tempfile, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "frontend_pick"))
import run as base  # noqa: E402
from briefs import BRIEFS  # noqa: E402
NOTE = "Follow the instructions of this skill for the request below. If they conflict with the request, the request wins."
LIMIT = 13.0  # raised from 10 by the user on 2026-12-29

STEP = ("Do this in two steps. Step 1, now: write only server.py, complete. The page comes in step 2, so don't write index.html yet.",
        "Do this in two steps. Step 1 is finished: server.py is in this folder. Step 2, now: read server.py, then write index.html, complete. Change server.py only if it has a mistake.")

def prompt(arm, task):
    if arm == "simple":
        return BRIEFS[task]
    body = (HERE / "skills" / f"{arm}.md").read_text(encoding="utf-8").split("\n---", 1)[1].strip()
    return f"{NOTE}\n\n<skill>\n{body}\n</skill>\n\n# Request\n\n{BRIEFS[task]}"

class R(base.Runner):
    def __init__(self):
        self.key, self.on_key, self.lock, self.stop = {}, threading.Event(), threading.Lock(), threading.Event()
        self.path = HERE / "results.json"
        self.runs = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []
        old = [HERE.parent / "skill_pick" / "results.json", *(HERE.parent / "frontend_pick").glob("results*.json"), HERE / "maker.json", HERE / "pilot.json"]
        spent = sum(r["charged_usd"] for r in self.runs) + sum(r["charged_usd"] for p in old if p.exists() for r in json.loads(p.read_text(encoding="utf-8")))
        self.budget, self.exe = base.Budget(LIMIT, spent), base.find_claude()  # the backup key is never used here

    def one(self, job):
        task, rep, arm = job
        key = f"{task}/{rep}/{arm}"
        if self.stop.is_set() or any(r["key"] == key and r["status"] != "infra" for r in self.runs):
            return
        if not self.budget.reserve(2 * base.CAP):
            self.stop.set(); return
        root, got = Path(tempfile.mkdtemp(prefix="full-")), None
        try:
            ws = root / "ws"; ws.mkdir()
            calls = []
            for n, step in enumerate(STEP):
                calls.append(self.call(prompt(arm, task) + "\n\n" + step, ws, root / f"logs{n}"))
                if calls[-1]["infra"] or not (ws / "server.py").exists(): break
            got = {"status": next((c["status"] for c in calls if c["status"] != "ok"), "ok"), "infra": next((c["infra"] for c in calls if c["infra"]), None),
                   "wall_s": [c["wall_s"] for c in calls], "charged_usd": sum(c["charged_usd"] for c in calls), "calls": calls}
            made = [n for n in ("server.py", "index.html") if (ws / n).exists()]
            if not got["infra"]:
                out = HERE / "apps" / task / str(rep) / arm; out.mkdir(parents=True, exist_ok=True)
                for n in made: shutil.copyfile(ws / n, out / n)
        finally:
            self.budget.settle(2 * base.CAP, got["charged_usd"] if got else 2 * base.CAP); shutil.rmtree(root, ignore_errors=True)
        with self.lock:
            self.runs.append({"key": key, "task": task, "rep": rep, "arm": arm, "made": made, **got})
            tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self.runs, indent=1), encoding="utf-8"); tmp.replace(self.path)
        print(key, got["status"], made, got["wall_s"], f"${got['charged_usd']:.3f} total ${self.budget.spent:.2f}", flush=True)
        if got["infra"]:
            print("  stopped:", got["infra"]); self.stop.set()

if __name__ == "__main__":
    arms, tasks, reps = sys.argv[1].split(","), sys.argv[2].split(","), int(sys.argv[3])
    rng, r, jobs = random.Random(base.SEED), R(), []
    for rep in range(1, reps + 1):
        block = [(t, rep, a) for t in tasks for a in arms]; rng.shuffle(block); jobs += block
    with ThreadPoolExecutor(5) as pool: list(pool.map(r.one, jobs))
    sys.exit(3 if r.stop.is_set() else 0)
