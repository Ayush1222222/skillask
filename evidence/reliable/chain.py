"""The product from start to end: short message -> brain asks -> the person answers from the one thing they know -> Haiku builds -> hidden tests.
Two conversations per job and model, two builds per conversation. The brief is added to the message; no skill text."""
import json, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path[:0] = ["<local>/src", "<local>/brain", str(Path(__file__).parent)]
from skillgate import brain as B
import grade as G, jobs as JB
SK = json.loads(Path("<local>/catalogue.json").read_text(encoding="utf-8")); M = {"sonnet": B.MODEL}
def facts(job):  # exactly what the product sends
    from skillgate import brain_cli as BC
    with tempfile.TemporaryDirectory() as d:
        for f, b in JB.J[job]["files"].items(): (Path(d) / f).parent.mkdir(parents=True, exist_ok=True); (Path(d) / f).write_bytes(b)
        return BC.files_in(d, JB.BARE[job][0])
def talk(x):
    job, m, n = x; ask, need = JB.BARE[job]; ans, told, price = [], False, 0
    for r in range(B.MAX_ROUNDS + 1):
        got = B.think({"request": ask, "files": facts(job), "skills": SK, "answers": ans, "round": r}, M[m]); price += got["call"]["list_price_usd"]
        if not got["questions"]: break
        for q, ids in zip(got["questions"], G.pick(ask, [need], got["questions"])): told |= bool(ids); ans.append({"question": q["question"], "answer": need + "." if ids else "You decide"})
    b = got["brief"]; said = list(dict.fromkeys(a["answer"] for a in ans if a["answer"] != "You decide")); text = ask + ("\n\nMore about how I use it: " + " ".join(said) if said else ""); return {"job": job, "model": m, "n": n, "asked": len(ans), "told": told, "price": price, "answers": ans, "brief": b, "text": text}
if __name__ == "__main__":
    with ThreadPoolExecutor(6) as p: r = list(p.map(talk, [(j, m, n) for j in JB.BARE if j != "report" for m in M for n in (1, 2)]))
    Path("talks.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    for x in r: print(x["job"], x["model"], x["n"], "asked", x["asked"], "| situation came out:", x["told"], f"| ${x['price']:.3f}")
