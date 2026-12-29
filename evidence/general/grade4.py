"""Check every result: grade4.py [folder]. Late or missing results fail every check."""
import json, sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import checks
from briefs3 import FILE
H = Path(__file__).parent; out = sys.argv[1] if len(sys.argv) > 1 else "runs"
runs = json.loads((H / f"{out}.json").read_text(encoding="utf-8"))
def one(r):
    d = H / out / r["task"] / str(r["rep"]) / r["arm"]; f = d / FILE[r["task"]]
    if r["status"] != "ok" or not f.exists(): why = "late or missing: " + r["status"]
    elif f.suffix == ".py" and checks.risky(f.read_text(encoding="utf-8")): why = f"not run, uses {checks.risky(f.read_text(encoding='utf-8'))}"
    else: return checks.grade(d, r["task"])
    return {k: {c.__name__: why for c in cs} for k, cs in checks.CHECKS[r["task"]].items()}
with ThreadPoolExecutor(6) as p: res = list(p.map(one, runs))
(H / f"{out}_graded.json").write_text(json.dumps([{**{k: r[k] for k in ("task", "rep", "arm", "status", "wall_s", "rating", "charged_usd")}, "checks": g} for r, g in zip(runs, res)], indent=1), encoding="utf-8")
t = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
for r, g in zip(runs, res):
    print(r["key"], r["wall_s"], r["rating"], {k: v for x in g.values() for k, v in x.items() if v})
    for k in ((r["task"], r["arm"]), ("ALL", r["arm"])):
        a = t[k]; w, h = list(g["works"].values()), list(g["holds"].values())
        a[0] += w.count(""); a[1] += len(w); a[2] += h.count(""); a[3] += len(h); a[4] += not any(w + h); a[5] += 1
for k, a in sorted(t.items()): print(f"{k[0]:7} {k[1]}  works {a[0]}/{a[1]} = {a[0]/a[1]:.0%}   holds up {a[2]}/{a[3]} = {a[2]/a[3]:.0%}   all right {a[4]}/{a[5]}")
