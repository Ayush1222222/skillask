"""measure.py dev|exam|<file.json> [--show]   How often the router picks right, wrong or nothing. The exam never shows prompts."""
import argparse
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from router.config import RouterConfig  # noqa: E402
from router.engine import build_index, route  # noqa: E402

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("set")
p.add_argument("--show", action="store_true")
p.add_argument("--embeddings", default="off", choices=("off", "local"))
a = p.parse_args()
rows = json.loads((HERE / f"{a.set}.json" if a.set in ("dev", "exam", "short") else Path(a.set)).read_text(encoding="utf-8"))
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    home = Path(tmp)
    cfg = RouterConfig(home=home, registry_dir=ROOT / "registry" / "skills", log_dir=home / "logs", cache_dir=home / "cache", embeddings=a.embeddings)
    if a.embeddings != "off":
        build_index(cfg.registry_dir, cfg)
    by = Counter()
    n = {"right": 0, "wrong": 0, "missed": 0, "false pick": 0, "quiet": 0}
    for r in rows:
        got = route(r["prompt"], ROOT, config=cfg)
        by[got.decided_by] += 1
        want, sel = r["skill"], got.selected_skills
        kind = ("quiet" if not sel else "false pick") if want is None else ("missed" if not sel else "right" if sel[0] == want else "wrong")
        n[kind] += 1
        if a.show and "exam" not in a.set and kind not in ("right", "quiet"):
            print(f"{kind:10} want={want} got={sel} {got.confidence} | {got.reason[:95]} | {r['prompt'][:110]!r}")
need, none = n["right"] + n["wrong"] + n["missed"], n["false pick"] + n["quiet"]
print(f"{a.set}: skill needed: right {n['right']}/{need}, wrong {n['wrong']}, missed {n['missed']} | none needed: false picks {n['false pick']}/{none} | decided by {dict(by)}")
