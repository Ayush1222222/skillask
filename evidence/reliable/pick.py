"""The brain picks one skill per job, once from ours and once from GitHub's, before any run. On the plan."""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path[:0] = ["<local>/src", "<local>/brain"]
from skillgate import brain as B
import catalogue as C
from jobs import J
E_ = Path("<local>/found"); ours = [s for s in C.OUT if s["source"] == "ours"]; hub = [s for s in C.OUT if s["source"] == "GitHub"]
FILES = {"python-error-handling": "wshobson_agents__plugins_python-development_skills_python-error-handling*", "race-conditions": "yanko-belov*", "idempotency-keys": "Sir-chawakorn*", "python-background-jobs": "wshobson*python-background-jobs*", "error-handling-patterns": "wshobson*error-handling-patterns*", "db-concurrency": "soyenriquerocha*", "lock-at-the-chokepoint": "randommonicle*", "ddia-principles": "luoling8192*"}
paths = {}
for n, g in FILES.items():
    f = sorted(E_.glob(g)); assert len(f) == 1, (n, f); paths[n] = str(f[0])
    if n not in {s["id"] for s in hub}: hub.append({"id": n, "source": "GitHub", "about": C.head(f[0]), "record": "Not tested yet."})
def one(x):
    job, way = x; st = {"request": J[job]["ask"], "files": "Files: " + ", ".join(J[job]["files"]), "skills": ours if way == "ours" else hub, "round": B.MAX_ROUNDS}
    b = B.think(st)["brief"]; return job, way, b["skill"], b["skill_reason"]
if __name__ == "__main__":
    with ThreadPoolExecutor(6) as p: r = list(p.map(one, [(j, w) for w in ("ours", "github") for j in J]))
    for x in r: print(*x, sep=" | ")
    json.dump({"picks": [x for x in r], "github_files": paths}, open("picks.json", "w"), indent=1)
