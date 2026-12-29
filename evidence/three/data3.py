"""Write data and truth: data3.py <out> <seeds> <tasks>. Styles: A goal, C goal and steps. D is C plus the note SkillGate adds by hook."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "hard"))
import tasks3 as t
H = Path(__file__).parent; out, seeds, fam = sys.argv[1], [int(s) for s in sys.argv[2].split(",")], sys.argv[3].split(","); d, k = {}, {}
for f in fam:
    ask = {"A": t.GOAL[f], "C": t.GOAL[f] + "\n\n" + t.RECIPE[f]}; ask["D"] = ask["C"]
    for s in seeds: files, truth, lit = t.make(f, s); n = f"{f}/hard/{s}"; d[n] = {"files": files, "names": t.NAMES[f], "packages": "numpy, pandas, scipy and statsmodels are installed.", "ask": ask}; k[n] = {"truth": truth, "recipe": lit}
(H / f"{out}_data.json").write_text(json.dumps(d), encoding="utf-8"); (H / f"{out}_key.json").write_text(json.dumps(k, indent=1), encoding="utf-8"); print(len(d), "sets")
