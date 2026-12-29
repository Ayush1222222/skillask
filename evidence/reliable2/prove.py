from concurrent.futures import ThreadPoolExecutor
import holdtests as tests, ref
from jobs import J
def one(x):
    job, name, code, want = x; got = [n for _, n, ok in tests.grade(job, {J[job]["file"]: code}) if not ok]; return job, name, sorted(got), sorted(want)
with ThreadPoolExecutor(3) as p: r = list(p.map(one, ref.R))
for j, n, g, w in r: print("ok   " if g == w else "WRONG", j, "|", n, "|", "" if g == w else f"failed {g}, should fail {w}")
print(sum(g == w for _, _, g, w in r), "of", len(r))
