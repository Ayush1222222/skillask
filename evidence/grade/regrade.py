"""Regrade the saved real jobs. The grader gets the project and files only, in mixed order. 'name' is left out: those runs could see the rules."""
import json, random, collections
from concurrent.futures import ThreadPoolExecutor
from graders import grade, verdict
runs = [x for x in json.load(open("../naming/counted.json", encoding="utf-8")) if x["kind"] == "real" and x["arm"] in ("load", "none")]
order = list(range(len(runs))); random.Random(29).shuffle(order)
def one(i): return i, grade(runs[i]["skill"], runs[i]["files"])
with ThreadPoolExecutor(4) as p: got = dict(p.map(one, order))
out = [{"skill": r["skill"], "arm": r["arm"], "rep": r["rep"], "status": r["status"], "verdict": verdict(got[i]), "checks": got[i]} for i, r in enumerate(runs)]
json.dump(out, open("regrade.json", "w"), indent=1)
t = collections.defaultdict(lambda: collections.defaultdict(list)); sh = collections.Counter()
for r in out:
    t[r["skill"]][r["arm"]].append(r["verdict"])
    for q, n, w, v, x in r["checks"]:
        if q == "shown" and v is not None: sh[n, r["arm"], v] += 1
for s, a in t.items(): print(f"{s:30} load {a['load']}  none {a['none']}")
print(collections.Counter((r["arm"], r["verdict"]) for r in out), collections.Counter(r["status"] for r in out))
for r in out:
    if r["verdict"] not in ("good", "yours to grade"): print(r["skill"], r["arm"], r["rep"], [(n, v, x[:200]) for q, n, w, v, x in r["checks"] if q != "shown" and v is not True])
print({k: v for k, v in sh.items()})
