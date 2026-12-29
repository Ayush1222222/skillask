"""After the fact, not part of the frozen score: the bad-row checks again with a file of 60 good orders, and what plain `spend.py` prints."""
import json, re, shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import checks as c
H = Path(__file__).parent; GOOD = "".join(f"{2000+i},{1+i%28:02d}/11/2026,Buyer {i},LS6 2AB,Mug,1,£10.00\n" for i in range(60))
def bad(x): x.clean(GOOD + "3050,03/12/2026,Ana Costa,M4 1HQ,Bowl,two,£22.50\n").calm().ok().shows("600.00"); assert re.search(r"(?i)3050|skip|ignor|left out|reject|problem|invalid|warning", x.out + x.err)
def date(x): x.clean(GOOD + "3050,31/02/2026,Ana Costa,M4 1HQ,Bowl,1,£22.50\n").calm().ok(); assert not any(re.match(r"2026-0[23]", r["date"]) for r in x.rows())
def one(j): t, a, n = j; return a, n.__name__, not c.once(H / "runs/data" / str(t) / a, "data", n)
with ThreadPoolExecutor(6) as p: got = Counter((a, n) for a, n, ok in p.map(one, [(t, a, n) for t in range(1, 6) for a in "ABCD" for n in (bad, date)]) if ok)
print({f"{a} {n}": f"{got[a, n]}/5" for a in "ABCD" for n in ("bad", "date")})
for a in "AC":
    x = c.Box(H / "runs/cli/1" / a, "cli"); x.run("spend.py", **c.S); print("----", a, x.code, (x.out + x.err)[:500])
    c.add(x, "5", "food", "alpha"); x.run("spend.py", "remove", "1", **c.S); print("remove:", x.code, (x.out + x.err)[:300]); shutil.rmtree(x.dir)
