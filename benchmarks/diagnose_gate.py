"""Which gate rule holds back a right first choice? Same 130 prompts; diagnosis only, nothing is changed. Prints totals only."""
import re, sys, json
from collections import Counter
from pathlib import Path
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "src")]
from router import hybrid as H
R = [r for r in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["rows"] if r["system"] == "skillgate"]
def f(r, k):
    m = re.search(rf"(?<![a-z]){k}=(-?[\d.]+)", str(r["reason"])); return float(m.group(1)) if m else None
def auc(p, n): return sum((a > b) + .5 * (a == b) for a in p for b in n) / (len(p) * len(n))
for s in (30, 300, 3000):
    held = [r for r in R if r["size"] == s and r["gold"] and r["ranking"][:1] and r["ranking"][0] in r["gold"] and not r["selected"]]
    c = Counter()
    for r in held:
        d, ce, m, z = f(r, "dense"), f(r, "ce"), f(r, "margin"), f(r, "z")
        if d is None: c["stopped before scoring"] += 1; continue
        why = [n for n, bad in (("match-by-meaning score too low", d < H.DENSE_ABS_MIN), ("reranker below floor", ce < H.CE_FLOOR), ("lead too small", m < H.MARGIN_MIN)) if bad]
        c[" + ".join(why) or "other"] += 1
    none = [r for r in R if r["size"] == s and not r["gold"] and f(r, "dense") is not None]
    ok = [r for r in held if f(r, "dense") is not None]
    print(s, "held back", len(held), dict(c)); print("   telling held-back-right from nothing-needed (0.5 = coin flip):", {k: round(auc([f(r, k) for r in ok], [f(r, k) for r in none]), 2) for k in ("ce", "dense", "ens", "margin")})
