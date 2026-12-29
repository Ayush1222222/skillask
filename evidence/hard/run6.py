"""Run the hard tasks: run6.py <styles> <families> <seeds> <out>. Run with the v1 .venv. Resumes by itself. Never uses the backup key."""
import json, os, random, shutil, subprocess, sys, tempfile, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).parent; ROOT = HERE.parent; PY = HERE / ".venv" / "Scripts" / "python.exe"
sys.path[:0] = [str(ROOT / "frontend_pick"), str(ROOT / "triple")]
import run as base  # noqa: E402
import tests as web  # noqa: E402  (its reader for risky code)
web.RISKY = web.RISKY | {"socket", "urllib", "http", "requests", "httpx", "aiohttp", "ssl", "asyncio", "pickle"}
STEP = ["Step 1: write analysis.py, a Python script that works on {file} in this folder. You can't run it yourself. It will be run for you once in this folder, and what it prints will be saved in output.txt. You can read files here. Packages: {packages}",
        "Step 2: analysis.py was run and output.txt holds what it printed. Read it. Then either change analysis.py, and it will be run once more, or finish now. {finish}",
        "Step 3: analysis.py was run again and output.txt holds what it printed. Finish now. {finish}"]
FINISH = 'To finish, write two files. answer.json holds the answer for each case, like {"%s": ...}. report.md is for the person who asked, who doesn\'t know statistics: at most 200 words on how you got there, with your answer for each case.'

def spent_elsewhere(own):
    T, G = ROOT / "triple", ROOT / "general"
    files = [ROOT / "skill_pick" / "results.json", *(ROOT / "frontend_pick").glob("results*.json"), *(T / n for n in ("results.json", "maker.json", "pilot.json")), G / "runs.json", G / "runs_pilot.json", *(p for p in HERE.glob("*.json") if p != own and p.stem in ("runs", "runs_pilot", "screen", "main"))]
    return sum(r["charged_usd"] for p in files if p.exists() for r in json.loads(p.read_text(encoding="utf-8")))

class R(base.Runner):
    def __init__(self, out, data):
        self.key, self.on_key, self.lock, self.stop, self.out, self.data = {}, threading.Event(), threading.Lock(), threading.Event(), out, data
        self.path = HERE / f"{out}.json"; self.runs = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []
        self.budget, self.exe = base.Budget(10.0, sum(r["charged_usd"] for r in self.runs) + spent_elsewhere(self.path)), base.find_claude()

    def execute(self, ws):
        """Run the script Haiku wrote, in its own folder, after reading it for things it has no reason to use."""
        f = ws / "analysis.py"
        if not f.exists(): (ws / "output.txt").write_text("analysis.py was not found.", encoding="utf-8"); return "missing"
        bad = web.risky(f.read_text(encoding="utf-8", errors="replace"))
        if bad: (ws / "output.txt").write_text(f"Not run. These are not allowed here: {', '.join(bad)}", encoding="utf-8"); return f"refused {bad}"
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ} | {"PYTHONIOENCODING": "utf-8", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
        try: p = subprocess.run([str(PY), "analysis.py"], cwd=ws, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60); text, how = (p.stdout + p.stderr).decode("utf-8", "replace"), f"exit {p.returncode}"
        except subprocess.TimeoutExpired: text, how = "Stopped after 60 seconds.", "timeout"
        (ws / "output.txt").write_text(text[:30000], encoding="utf-8"); return how

    def one(self, job):
        family, version, seed, style = job; key = f"{family}/{version}/{seed}/{style}"
        if self.stop.is_set() or any(r["key"] == key and r["status"] != "infra" for r in self.runs): return
        d = self.data[f"{family}/{version}/{seed}"]; root = Path(tempfile.mkdtemp(prefix="hard-")); calls, how, status = [], [], "ok"
        try:
            ws = root / "ws"; ws.mkdir(); [(ws / k).write_text(v, encoding="utf-8") for k, v in d["files"].items()]
            for n, step in enumerate(STEP):
                before = (ws / "analysis.py").read_bytes() if n == 1 and (ws / "analysis.py").exists() else None
                if not self.budget.reserve(base.CAP): self.stop.set(); status = "infra"; print("money limit"); break
                cost = base.CAP
                try: c = self.call(d["ask"][style] + "\n\n" + step.replace("{file}", " and ".join(d["files"])).replace("{packages}", d["packages"]).replace("{finish}", FINISH % d["names"][0]), ws, root / f"logs{n}"); cost = c["charged_usd"]
                finally: self.budget.settle(base.CAP, cost)
                calls.append(c)
                if c["infra"]: status = "infra"; self.stop.set(); print("stopped:", c["infra"]); break
                if c["status"] != "ok": status = c["status"]
                if n and (ws / "answer.json").exists(): break
                if n < 2 and not (n == 1 and before == ((ws / "analysis.py").read_bytes() if (ws / "analysis.py").exists() else None)): how.append(self.execute(ws))
            o = HERE / self.out / key; made = []
            if status != "infra":
                o.mkdir(parents=True, exist_ok=True)
                for f in ("analysis.py", "output.txt", "answer.json", "report.md"):
                    if (ws / f).exists(): shutil.copyfile(ws / f, o / f); made.append(f)
        finally: shutil.rmtree(root, ignore_errors=True)
        with self.lock:
            self.runs.append({"key": key, "family": family, "version": version, "seed": seed, "style": style, "status": status, "made": made, "scripts": how, "wall_s": [c["wall_s"] for c in calls], "charged_usd": sum(c["charged_usd"] for c in calls), "calls": calls})
            tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self.runs, indent=1), encoding="utf-8"); tmp.replace(self.path)
        print(key, status, len(made), how, self.runs[-1]["wall_s"], f"${self.runs[-1]['charged_usd']:.3f} total ${self.budget.spent:.2f}", flush=True)

if __name__ == "__main__":
    styles, families, seeds, out = sys.argv[1], sys.argv[2].split(","), [int(s) for s in sys.argv[3].split(",")], sys.argv[4]
    data = json.loads((HERE / f"{out}_data.json").read_text(encoding="utf-8")); rng, r, jobs = random.Random(base.SEED), R(out, data), []
    for s in seeds:
        block = [(f, v, s, y) for f in families for v in ("hard",) for y in styles]; rng.shuffle(block); jobs += block
    with ThreadPoolExecutor(4) as pool: list(pool.map(r.one, jobs))
    sys.exit(3 if r.stop.is_set() else 0)
