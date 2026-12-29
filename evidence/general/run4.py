"""Make the results: run4.py <options> <tasks> <reps> [out-folder]. Run with the v1 .venv. Resumes by itself. Never uses the backup key."""
import json, random, re, shutil, sys, tempfile, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "frontend_pick"))
import run as base  # noqa: E402
from briefs3 import BRIEFS, FILE, SKILL  # noqa: E402
NOTE = "Follow the instructions of this skill for the request below. If they conflict with the request, the request wins."
SKILLS = HERE.parent / "registry" / "skills"

def prompt(arm, task):
    parts = []
    if arm in "CD":
        body = (SKILLS / f"{SKILL[task]}.md").read_text(encoding="utf-8").split("\n---", 1)[1].strip()
        parts.append(f"{NOTE}\n\n<skill>\n{body}\n</skill>")
    if arm in "BD": parts.append((HERE / "block.md").read_text(encoding="utf-8").strip())
    return "\n\n".join([*parts, "# Request\n\n" + BRIEFS[task]] if parts else [BRIEFS[task]])

class R(base.Runner):
    def __init__(self, out):
        self.key, self.on_key, self.lock, self.stop, self.out = {}, threading.Event(), threading.Lock(), threading.Event(), out
        self.path = HERE / f"{out}.json"; self.runs = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []
        T = HERE.parent / "triple"
        old = [HERE.parent / "skill_pick" / "results.json", *(HERE.parent / "frontend_pick").glob("results*.json"), T / "results.json", T / "maker.json", T / "pilot.json", *(p for p in HERE.glob("runs*.json") if p != self.path)]
        self.budget, self.exe = base.Budget(10.0, sum(r["charged_usd"] for r in self.runs) + sum(r["charged_usd"] for p in old if p.exists() for r in json.loads(p.read_text(encoding="utf-8")))), base.find_claude()

    def one(self, job):
        task, rep, arm = job; key = f"{task}/{rep}/{arm}"
        if self.stop.is_set() or any(r["key"] == key and r["status"] != "infra" for r in self.runs): return
        if not self.budget.reserve(base.CAP): self.stop.set(); print("money limit"); return
        root, got = Path(tempfile.mkdtemp(prefix="gen-")), None
        try:
            ws = root / "ws"; shutil.copytree(HERE / "given" / task, ws)
            got = self.call(prompt(arm, task), ws, root / "logs")
            log = (root / "logs" / "out").read_text(encoding="utf-8", errors="replace")
            m = re.search(r"Liked\W{0,4}(\d)\W+Works\W{0,4}(\d)\W+Holds up\W{0,4}(\d)", log); got["rating"] = m and [int(x) for x in m.groups()]
            made = (ws / FILE[task]).exists()
            if made and not got["infra"]:
                o = HERE / self.out / task / str(rep) / arm; o.mkdir(parents=True, exist_ok=True); shutil.copyfile(ws / FILE[task], o / FILE[task])
        finally:
            self.budget.settle(base.CAP, got["charged_usd"] if got else base.CAP); shutil.rmtree(root, ignore_errors=True)
        with self.lock:
            self.runs.append({"key": key, "task": task, "rep": rep, "arm": arm, "made": made, **got})
            tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self.runs, indent=1), encoding="utf-8"); tmp.replace(self.path)
        print(key, got["status"], made, got["wall_s"], got["rating"], f"${got['charged_usd']:.3f} total ${self.budget.spent:.2f}", flush=True)
        if got["infra"]: print("stopped:", got["infra"]); self.stop.set()

if __name__ == "__main__":
    arms, tasks, reps, out = sys.argv[1].split(","), sys.argv[2].split(","), int(sys.argv[3]), (sys.argv[4] if len(sys.argv) > 4 else "runs")
    rng, r, jobs = random.Random(base.SEED), R(out), []
    for rep in range(1, reps + 1):
        block = [(t, rep, a) for t in tasks for a in arms]; rng.shuffle(block); jobs += block
    with ThreadPoolExecutor(5) as pool: list(pool.map(r.one, jobs))
    sys.exit(3 if r.stop.is_set() else 0)
