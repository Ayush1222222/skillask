"""Does chunking help the router? ablate_chunks.py <chunks|whole|none> <size>. Same 130 frozen prompts, prints totals only."""
import json, sys, tempfile, time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "src")]
import eval_common as common, eval_library, eval_routing as v1
from router import chunks
from router.hybrid import route_hybrid
from router.index import Index
from router.local_ir import build_vector_store, load_vector_store
from router.workspace import Workspace
from router import hybrid; hybrid.CE_FLOOR = float("-inf")  # the veto is off here
kind, size = sys.argv[1], int(sys.argv[2]); original = chunks.chunk_body
if kind == "whole": chunks.chunk_body = lambda body, *a, **k: [" ".join(body.split())] if body.strip() else []
if kind == "none": chunks.chunk_body = lambda body, *a, **k: []
tmp = Path(tempfile.mkdtemp(prefix=f"abl-{kind}-{size}-")); lib = eval_library.prepare(size, common.REGISTRY, tmp / "lib"); cache = tmp / "cache"; cache.mkdir()
ix = Index.open(lib.registry, cache, time.monotonic() + 600, full_scan=False); assert ix.complete and ix.count() == size
info = build_vector_store(ix, lib.registry, cache); store = load_vector_store(lib.registry, cache, ix.digest()); suite, ws, rows = common.load_suite(), Workspace(), []
route_hybrid("optimize slow query", ix, store, ws); ms = []
for name in v1.SETS:
    for item in suite[name]:
        t = time.perf_counter(); h = route_hybrid(item["prompt"], ix, store, ws); ms.append((time.perf_counter() - t) * 1000)
        g, top, sel = item["gold"], [c["id"] for c in h["candidates"]][:1], list(h["selected"]); rows.append((name, item["id"], bool(g), bool(g and top and top[0] in g), bool(g and sel and sel[0] in g), bool(sel and (not g or sel[0] not in g))))
pos = [r for r in rows if r[2]]
print(json.dumps({"variant": kind, "skills": size, "pieces": info["body_chunks"], "best_guess_right": f"{sum(r[3] for r in pos)}/{len(pos)}", "right_skill_loaded": f"{sum(r[4] for r in pos)}/{len(pos)}", "wrong_skill_loaded": f"{sum(r[5] for r in rows)}/{len(rows)}", "median_ms": round(sorted(ms)[len(ms) // 2])}))
Path(sys.argv[3]).write_text(json.dumps(rows)) if len(sys.argv) > 3 else None
ix.close()
