import json, sys
from concurrent.futures import ThreadPoolExecutor
import holdtests as T
p = sys.argv[1]; R = json.load(open(p, encoding="utf-8"))
def g(r): r["grade"] = T.grade(r["job"], r["files"])
with ThreadPoolExecutor(3) as e: list(e.map(g, [r for r in R if r["job"] != "rename"]))
json.dump(R, open(p, "w", encoding="utf-8"), indent=1)
for j in dict.fromkeys(r["job"] for r in R): print(j, "fully good", sum(all(x[2] for x in r["grade"]) for r in R if r["job"] == j and not r["outside"]), "of", sum(r["job"] == j and not r["outside"] for r in R), {n for r in R if r["job"] == j for _, n, ok in r["grade"] if not ok})
