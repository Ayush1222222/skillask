"""One change: the reranker may still rank, but may not veto. Found by studying the 130 suite prompts, so gains on 30 and 300 are not proof. whatif_gate.py <now|noveto> <suite size | exam file>. Totals only."""
import json, sys, tempfile, time
from pathlib import Path
B = Path(__file__).parent; sys.path[:0] = [str(B), str(B.parent / "src")]
from router import hybrid
kind, what = sys.argv[1], sys.argv[2]; rows = []
if kind == "noveto": hybrid.CE_FLOOR = float("-inf")
tmp = Path(tempfile.mkdtemp(prefix=f"gate-{kind}-"))
if what.isdigit():
    import eval_common as common, eval_library, eval_routing as v1
    from router.index import Index
    from router.local_ir import build_vector_store, load_vector_store
    from router.workspace import Workspace
    lib = eval_library.prepare(int(what), common.REGISTRY, tmp / "lib"); cache = tmp / "cache"; cache.mkdir()
    ix = Index.open(lib.registry, cache, time.monotonic() + 600, full_scan=False); build_vector_store(ix, lib.registry, cache); store, suite = load_vector_store(lib.registry, cache, ix.digest()), common.load_suite()
    for name in v1.SETS:
        for item in suite[name]: rows.append((item["gold"], list(hybrid.route_hybrid(item["prompt"], ix, store, Workspace())["selected"])))
    ix.close()
else:
    from router.config import RouterConfig
    from router.engine import build_index, route
    cfg = RouterConfig(home=tmp, registry_dir=B.parent / "registry" / "skills", log_dir=tmp / "logs", cache_dir=tmp / "cache", embeddings="local"); build_index(cfg.registry_dir, cfg)
    for r in json.loads((B / "abstain" / f"{what}.json").read_text(encoding="utf-8")): rows.append(([r["skill"]] if r["skill"] else [], route(r["prompt"], B.parent, config=cfg).selected_skills))
need = [r for r in rows if r[0]]; none = [r for r in rows if not r[0]]
print(f"{what:>10} {kind:6} right skill loaded {sum(bool(s) and s[0] in g for g, s in need)}/{len(need)}, wrong skill {sum(bool(s) and s[0] not in g for g, s in need)}, silent {sum(not s for g, s in need)} | not needed but loaded {sum(bool(s) for g, s in none)}/{len(none)}")
