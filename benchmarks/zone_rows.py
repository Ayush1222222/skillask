"""Seen messages only: the top candidate's numbers, with the block off. zone_rows.py <set or size> <out.json>"""
import json, sys, tempfile, time
from pathlib import Path
B = Path(__file__).parent; sys.path[:0] = [str(B), str(B.parent / "src")]
from router import hybrid
from router.index import Index
from router.local_ir import build_vector_store, load_vector_store
from router.workspace import Workspace
import eval_common as common, eval_library, eval_routing as v1, re
hybrid.CE_FLOOR = float("-inf"); what, out = sys.argv[1], sys.argv[2]; tmp = Path(tempfile.mkdtemp(prefix="zone-")); cache = tmp / "c"; cache.mkdir()
if what.isdigit():
    reg = eval_library.prepare(int(what), common.REGISTRY, tmp / "lib").registry; suite = common.load_suite(); items = [(i["prompt"], i["gold"]) for n in v1.SETS for i in suite[n]]
else: reg = B.parent / "registry" / "skills"; items = [(r["prompt"], [r["skill"]] if r["skill"] else []) for r in json.loads((B / "abstain" / f"{what}.json").read_text(encoding="utf-8"))]
ix = Index.open(reg, cache, time.monotonic() + 600, full_scan=False); build_vector_store(ix, reg, cache); st = load_vector_store(reg, cache, ix.digest()); rows = []
for p, gold in items:
    r = hybrid.route_hybrid(p, ix, st, Workspace()); g = lambda k: (lambda m: float(m.group(1)) if m else None)(re.search(rf"(?<![a-z]){k}=(-?[\d.]+)", r["reason"]))
    rows.append({"gold": gold, "sel": r["selected"], "top": (r["candidates"] or [{}])[0].get("id"), "dense": g("dense"), "ens": g("ens"), "margin": g("margin"), "ce": g("ce")})
ix.close(); Path(out).write_text(json.dumps(rows))
