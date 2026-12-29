"""Write the data and the truth for a set of runs: data.py <out> <seeds>. Truth goes to a separate file that the runner never opens."""
import json, sys
from pathlib import Path
import tasks as t
H = Path(__file__).parent; out, seeds = sys.argv[1], [int(s) for s in sys.argv[2].split(",")]; d, k = {}, {}
for f in t.GOAL:
    for v in ("fits", "misleads"):
        for s in seeds:
            text, truth, lit = t.make(f, v, s); n = f"{f}/{v}/{s}"; k[n] = {"truth": truth, "recipe": lit}
            d[n] = {"file": t.FILE[f], "text": text, "names": t.NAMES[f], "packages": t.PACKAGES, "ask": {y: t.ask(f, y) for y in "ABCD"}}
(H / f"{out}_data.json").write_text(json.dumps(d), encoding="utf-8"); (H / f"{out}_key.json").write_text(json.dumps(k, indent=1), encoding="utf-8"); print(len(d), "files")
