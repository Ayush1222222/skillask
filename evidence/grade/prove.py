"""Prove the grader before use: every hand-written answer must get the right verdict."""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from cases import cases
from graders import grade, verdict
def one(c): s, n, want, files = c; k = grade(s, files); return {"project": s, "answer": n, "should": want, "is": verdict(k), "not passed": [(x[1], x[3], x[4][:140]) for x in k if x[0] != "shown" and x[3] is not True]}
with ThreadPoolExecutor(4) as p: r = list(p.map(one, list(cases())))
json.dump(r, open("proof.json", "w"), indent=1); bad = [x for x in r if x["should"] != x["is"]]
print(len(r) - len(bad), "of", len(r), "answers graded right"); [print("WRONG", x) for x in bad]
if "-v" in sys.argv: [print(x["project"], x["answer"], x["is"], [n[0] for n in x["not passed"]]) for x in r if x["should"] == "bad"]
