"""Fresh data for sensor and leaflets, styles C and D."""
import json, sys
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H.parent / "hard"))
import tasks2 as t
from tasks import PACKAGES
d, k = {}, {}
for f in ("sensor", "leaflets"):
    for s in range(11, 17): files, truth, lit = t.make(f, s); n = f"{f}/hard/{s}"; ask = t.GOAL[f] + "\n\n" + t.RECIPE[f]; d[n] = {"files": files, "names": t.NAMES[f], "packages": PACKAGES, "ask": {"C": ask, "D": ask}}; k[n] = {"truth": truth, "recipe": lit}
(H / "repeat_data.json").write_text(json.dumps(d), encoding="utf-8"); (H / "repeat_key.json").write_text(json.dumps(k, indent=1), encoding="utf-8"); print(len(d), "sets")
