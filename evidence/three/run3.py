"""The hard-task loop of run6/run7 for tasks3, on the key: run3.py <out> <styles> <families> <seeds>. Style D gets SkillGate's note through a real prompt hook."""
import json, random, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H.parent / "hard"))
import run6, run7
run6.HERE = H; here = threading.local()
class T(run7.K):
    def one(self, job): here.style = job[3]; super().one(job)
    def call(self, prompt, ws, logs):
        if here.style == "D":
            (ws / ".claude").mkdir(exist_ok=True); (ws / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": f'"<local>/python.exe" "{(H / "note_hook.py").as_posix()}"', "timeout": 12}]}]}}), encoding="utf-8")
        got = super().call(prompt, ws, logs); got["note_seen"] = "Make sure the method fits the data" in (logs / "out").read_text(encoding="utf-8", errors="replace"); return got
if __name__ == "__main__":
    out, styles, fam, seeds = sys.argv[1], sys.argv[2], sys.argv[3].split(","), [int(s) for s in sys.argv[4].split(",")]
    data = json.loads((H / f"{out}_data.json").read_text(encoding="utf-8")); r = T("<local>/.env", out, data); rng, jobs = random.Random(29), []
    for s in seeds: b = [(f, "hard", s, y) for f in fam for y in styles]; rng.shuffle(b); jobs += b
    with ThreadPoolExecutor(4) as pool: list(pool.map(r.one, jobs))
    print("note seen", {y: [sum(c.get("note_seen", False) for x in r.runs if x["style"] == y for c in x["calls"]), sum(len(x["calls"]) for x in r.runs if x["style"] == y)] for y in styles}, f"key total ${r.budget.spent:.2f}"); sys.exit(3 if r.stop.is_set() else 0)
