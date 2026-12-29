"""Write data and truth: data6.py <out> <seeds> [tasks]. The truth goes to a file the runner never opens."""
import json, sys
from pathlib import Path
import tasks2 as t
from tasks import CHECK, PACKAGES
H = Path(__file__).parent; out, seeds = sys.argv[1], [int(s) for s in sys.argv[2].split(",")]; d, k = {}, {}
for f in (sys.argv[3].split(",") if len(sys.argv) > 3 else t.GOAL):
    ask = {y: "\n\n".join([t.GOAL[f], *([t.RECIPE[f]] if y in "CD" else []), *([CHECK] if y in "BD" else [])]) for y in "ABCD"} | {"E": (H / "look_first.md").read_text(encoding="utf-8").strip() + "\n\n# Request\n\n" + t.GOAL[f]}
    for s in seeds:
        files, truth, lit = t.make(f, s); n = f"{f}/hard/{s}"; d[n] = {"files": files, "names": t.NAMES[f], "packages": PACKAGES, "ask": ask}; k[n] = {"truth": truth, "recipe": lit}
(H / f"{out}_data.json").write_text(json.dumps(d), encoding="utf-8"); (H / f"{out}_key.json").write_text(json.dumps(k, indent=1), encoding="utf-8"); print(len(d), "sets")
