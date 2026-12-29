"""The untouched files of every project. The cleanup script is only read."""
import sys; sys.path.insert(0, "../naming")
from jobs import J
from concurrent.futures import ThreadPoolExecutor
from graders import grade, verdict
def one(j): c = grade(j[0], j[1]); return j[0], verdict(c), [(n, v, x[:160]) for q, n, w, v, x in c if v is not True]
with ThreadPoolExecutor(3) as p:
    for r in p.map(one, J): print(*r)
