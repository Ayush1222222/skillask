"""The frozen exam through the real route(). run_exam.py <old|new> <31|300|3000>. Prints totals only; rows go to a file without the messages."""
import hashlib, json, sys, tempfile
from pathlib import Path
H = Path(__file__).parent; N = Path("<local>/skillgate-next"); sys.path[:0] = [str(N / "src"), str(N / "benchmarks")]
line = next(l for l in (H / "FREEZE.sha256").read_text().splitlines() if "exam.json" in l); assert hashlib.sha256((H / "exam.json").read_bytes()).hexdigest() == line.split()[0], "exam changed"
import eval_library
from router import hybrid
from router.config import RouterConfig
from router.engine import build_index, route
from router.intent import gives_method_steps
arm, size = sys.argv[1], int(sys.argv[2])
if arm == "old": hybrid.CE_FLOOR = -10.5
tmp = Path(tempfile.mkdtemp(prefix=f"ex-{arm}-")); reg = N / "registry" / "skills"
if size > 31: reg = eval_library.prepare(size, reg, tmp / "lib").registry
cfg = RouterConfig(home=tmp, registry_dir=reg, log_dir=tmp / "logs", cache_dir=tmp / "cache", embeddings="local"); info = build_index(reg, cfg); rows = []
for n, r in enumerate(json.loads((H / "exam.json").read_text(encoding="utf-8"))):
    g = route(r["prompt"], tmp, config=cfg); assert g.decided_by not in ("deterministic",), g.reason[:80]
    rows.append({"n": n, "want": r["skill"], "kind": r["kind"], "got": g.selected_skills, "hint": g.hint if arm == "new" else None, "top": [c["id"] for c in g.candidates], "by": g.decided_by, "ms": g.latency_ms, "steps": gives_method_steps(r["prompt"])})
(H / f"exam_{arm}_{size}.json").write_text(json.dumps(rows, indent=1)); need = [r for r in rows if r["want"]]; none = [r for r in rows if not r["want"]]; ok = lambda r: r["got"][:1] == [r["want"]]
print(arm, info["skills"], "skills | right", sum(map(ok, need)), "of", len(need), "wrong", sum(bool(r["got"]) and not ok(r) for r in need), "silent", sum(not r["got"] for r in need), "| loaded when not needed", sum(bool(r["got"]) for r in none), "of", len(none), "| suggested: right", sum(r["hint"] == r["want"] for r in need), "wrong", sum(bool(r["hint"]) and r["hint"] != r["want"] for r in need), "not needed", sum(bool(r["hint"]) for r in none), "| steps", sum(r["steps"] for r in rows), "| ms", sorted(r["ms"] for r in rows)[len(rows) // 2])
