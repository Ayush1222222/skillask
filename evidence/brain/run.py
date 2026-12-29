"""run.py dev|test [workers]: brain, plain and none on the same requests, with pretend users, on the plan. Resumes."""
import json, random, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, "<local>/src"); HERE = Path(__file__).parent; sys.path.insert(0, str(HERE))
from skillgate import brain as B
import cases, grade, low
SKILLS = json.loads((HERE / "catalogue.json").read_text(encoding="utf-8")); T, L, O = B._TEXT, B._LIST, B._object
PLAIN = """You help a person before work starts. Ask clarifying questions if needed, at most four at a time, each with two to four options. When you have enough, ask nothing and give the final brief. Always fill in the brief with what you know so far: the goal, everything it must meet, your assumptions, and the id of the one skill from the list that fits, or "none"."""
PLAIN_S = O(questions={"type": "array", "items": O(question=T, options=L)}, brief=B.BRIEF)
def run(name, case, uid, way, rep=1):
    user, ans, asked, unknown, log, calls, told = case["users"][uid], [], 0, 0, [], [], set()
    for n in range(4):
        state = {"request": case["ask"], "files": case["files"], "skills": SKILLS, "answers": ans, "round": n}
        if way in ("brain", "short", "small"):
            got = B.think(state, "claude-haiku-5-5" if way == "small" else B.MODEL); qs, brief = [{"question": q["question"], "options": q["options"]} for q in got["questions"]], got["brief"]; calls.append(got["call"])
        else:
            body = json.dumps({"request": case["ask"], "facts_from_files": case["files"], "questions_and_answers": ans, "skills": SKILLS} | ({"rounds_left": 3 - n} if way == "plain" else {"note": "No questions are possible."}), ensure_ascii=False, indent=1)
            got, c = B.ask_model(PLAIN, body, PLAIN_S); qs, brief = (got["questions"][:4] if way == "plain" and n < 3 else []), got["brief"]; calls.append(c)
        if not qs: break
        for q, ids in zip(qs, grade.pick(case["ask"], user["needs"], qs)):  # the person speaks only in the words of their own needs
            asked += 1; unknown += not ids; told |= set(ids); ans.append({"question": q["question"], "answer": " ".join(user["needs"][i - 1] + "." for i in ids) or "You decide"})
    v, doubt = grade.judge(user["needs"], brief)
    good = user["good"]; skill = None if good is None else (brief["skill"] in good if good else brief["skill"] == "none")
    return {"key": f"{name}/{uid}/{way}/{rep}", "case": name, "user": uid, "way": way, "complete": bool(case.get("complete")), "needs": len(user["needs"]), "verdicts": v, "doubt": doubt, "told": sorted(told), "asked": asked, "unknown": unknown, "rounds": len(calls) - 1,
            "skill": brief["skill"], "skill_ok": skill, "brief": brief, "answers": ans, "calls": calls, "thinking": log}
def table(rows):
    print("way    needs-right  wrong  questions(vague)  no-answer  questions(complete)  skill-right  sec/round")
    for w in ("brain", "plain", "short", "small", "none"):
        r = [x for x in rows if x["way"] == w]; v = [x for x in r if not x["complete"]]; c = [x for x in r if x["complete"]]; al = [y for x in v for y in x["verdicts"]]; sk = [x["skill_ok"] for x in r if x["skill_ok"] is not None]; s = sorted(y["seconds"] for x in r for y in x["calls"])
        if r: print(f"{w:6} {al.count('met'):3}/{len(al):3} {al.count('met')/max(1,len(al)):4.0%}  {al.count('wrong'):3}   {sum(x['asked'] for x in v)/max(1,len(v)):5.1f}            {sum(x['unknown'] for x in v):3}        {sum(x['asked'] for x in c)/max(1,len(c)):4.1f}                {sum(sk)}/{len(sk)}        {s[len(s)//2]}")
if __name__ == "__main__":
    WAYS = sys.argv[4].split(",") if len(sys.argv) > 4 else ("brain", "plain", "none"); which = sys.argv[1]; path = HERE / f"{which}.json"; rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []; have = {r["key"] for r in rows}; reps = int(sys.argv[3]) if len(sys.argv) > 3 else 1; lock, stop = threading.Lock(), threading.Event()
    jobs = [(n, c, u, w, i) for i in range(1, reps + 1) for n, c in (cases.DEV if which == "dev" else cases.TEST).items() for u in c["users"] for w in WAYS if f"{n}/{u}/{w}/{i}" not in have]; random.Random(7).shuffle(jobs)
    def go(j):
        if stop.is_set(): return
        try: r = run(*j)
        except low.MoneyLimit: stop.set(); print("money limit"); return
        except Exception as e: print("failed", j[0], j[2], j[3], type(e).__name__, str(e)[:160], flush=True); stop.set() if "limit" in str(e).lower() else None; return
        with lock: rows.append(r); path.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        print(r["key"], r["verdicts"].count("met"), "/", r["needs"], "asked", r["asked"], "unknown", r["unknown"], r["skill"], flush=True)
    with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 5) as p: list(p.map(go, jobs))
    table(rows); print("lost after being told:", [(r["key"], i) for r in rows for i in r["told"] if r["verdicts"][i - 1] != "met"]); print("right without being told:", [(r["key"], i + 1) for r in rows for i, x in enumerate(r["verdicts"]) if x == "met" and i + 1 not in r["told"] and r["way"] != "none"]); print(f"grading ${low.mine():.3f}"); print("models", sorted({m for r in rows for c in r["calls"] for m in c["models"]}))
