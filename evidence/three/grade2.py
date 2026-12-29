"""Score the hard tasks: grade6.py <out>."""
import json, re, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, "<local>/hard"); import tasks2 as t
H = Path(__file__).parent; out = sys.argv[1]; key = json.loads((H / f"{out}_key.json").read_text(encoding="utf-8")); runs = json.loads((H / f"{out}.json").read_text(encoding="utf-8")); rows = []
for r in runs:
    if r["status"] == "infra": continue
    k = key[f"{r['family']}/{r['version']}/{r['seed']}"]; o = H / out / r["key"]
    try: given = json.loads((o / "answer.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError): given = {}
    if isinstance(given, dict) and len(given) == 1 and isinstance(next(iter(given.values())), dict): given = next(iter(given.values()))
    ok = t.right(r["family"], given, k["truth"]); as_recipe = t.right(r["family"], given, k["recipe"]); traps = [n for n in ok if k["truth"][n] != k["recipe"][n]]
    rep = (o / "report.md").read_text(encoding="utf-8-sig") if (o / "report.md").exists() else ""
    rows.append({**{x: r[x] for x in ("key", "family", "version", "seed", "style", "status")}, "right": sum(ok.values()), "missing": 6 - sum(n in given or (False) for n in ok), "trap_as_recipe": sum(as_recipe[n] for n in traps), "traps": len(traps), "trap_right": sum(ok[n] for n in traps), "given": given, "report_words": len(rep.split())})
(H / f"{out}_graded.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
for r in sorted(rows, key=lambda r: r["key"]): print(r["key"], r["status"], f"{r['right']}/6", f"trap: right {r['trap_right']}, as recipe {r['trap_as_recipe']} of {r['traps']}" if r["traps"] else "", "missing" if r["missing"] else "")
a = defaultdict(list)
for r in rows:
    for f in (r["family"], "ALL"): a[f, r["version"], r["style"]].append(r)
print()
for (f, v, y), x in sorted(a.items()): print(f"{f:7}{v:9}{y}  right {sum(r['right'] for r in x)}/{6 * len(x)} = {sum(r['right'] for r in x) / 6 / len(x):.0%}" + (f"   fell for the recipe {sum(r['trap_as_recipe'] for r in x)}/{sum(r['traps'] for r in x)}" if True else "") + f"   perfect {sum(r['right'] == 6 for r in x)}/{len(x)}")
