"""Pretend user and grader. The small model only points at needs by number; code does the talking and the counting."""
import re
from low import ask, B
T, O = B._TEXT, B._object
PICK_S = O(answers={"type": "array", "items": O(question_number={"type": "integer"}, why=T, need_numbers={"type": "array", "items": {"type": "integer"}})})
PICK = """A person asked an assistant for something. `needs` is everything that person has in mind, numbered. The assistant now asks the numbered `questions`.
For each question, give the numbers of the needs that answer it: what a normal person would say if asked exactly this.
- A need answers a question when it says something about the thing asked, also when it fits none of the offered options.
- A need that is only on a nearby subject doesn't count. Asking about the look doesn't bring out who the visitors are.
- A broad question brings out only the one or two needs closest to its words.
- If no need answers it, give an empty list. That is common and fine.
In `why`, say in a few words what the question asks. Give one entry for every question."""
PART = O(part=T, evidence=T, verdict={"type": "string", "enum": ["met", "missing", "wrong"]})
JUDGE_S = O(results={"type": "array", "items": O(need_number={"type": "integer"}, parts={"type": "array", "items": PART})})
JUDGE = """Somebody will do a job using only `brief`. Check for each numbered need of the person whether the brief takes care of it.
First split the need into its separate parts: every who, where, when, how much, what and how in it. "It is read on paper by the owners" has two parts. Many needs have just one part. Reasons and background ("because they get along well") aren't parts.
For each part, copy into `evidence` the one passage of the brief (from goal, must or assumptions) that says most about it, word for word and in one piece. Leave it empty if there is none. Then decide:
- met: following the brief gives the person this part. Other words are fine, and so is saying it as an assumption.
- wrong: the brief says or assumes something that can't go together with this part, also when it does so without naming it. "Dad helps to plan it" breaks "it is a surprise". A small extra beside the thing asked for breaks nothing.
- missing: everything else: not mentioned, too vague, or left open.
Judge only what is written. Don't assume that a sensible worker would think of it. Give one entry for every need."""
def whole(parts):
    v = [p["verdict"] for p in parts]; return "wrong" if "wrong" in v else "missing" if "missing" in v or not v else "met"
def number(xs): return {str(i + 1): x for i, x in enumerate(xs)}
def flat(s): return " ".join(re.sub(r"[^\w£$%.,]+", " ", str(s).lower()).split()).strip(" .,")
def _numbers(items, key, n):
    if sorted(i[key] for i in items) != list(range(1, n + 1)): raise RuntimeError("the small model skipped or repeated an item")
def pick(request, needs, questions):
    if not needs: return [[] for _ in questions]
    for _ in range(3):
        a = ask(PICK, {"request": request, "needs": number(needs), "questions": number(questions)}, PICK_S, "user")["answers"]
        try: _numbers(a, "question_number", len(questions)); return [sorted({n for n in x["need_numbers"] if 1 <= n <= len(needs)}) for x in sorted(a, key=lambda x: x["question_number"])]
        except RuntimeError: continue
    raise RuntimeError("the pretend user kept skipping questions")
def once(needs, brief):
    text = flat(" ".join([brief["goal"], *brief["must"], *brief["assumptions"]]))
    for _ in range(3):
        r = ask(JUDGE, {"needs": number(needs), "brief": {k: brief[k] for k in ("goal", "must", "assumptions")}}, JUDGE_S, "judge")["results"]
        try: _numbers(r, "need_number", len(needs))
        except RuntimeError: continue
        # A verdict that leans on words that aren't in the brief is thrown away, and the judge must do it again.
        if all(p["verdict"] == "missing" or (flat(p["evidence"]) and flat(p["evidence"]) in text) for x in r for p in x["parts"]): return [whole(x["parts"]) for x in sorted(r, key=lambda x: x["need_number"])]
    raise RuntimeError("the judge kept quoting words that are not in the brief")
def judge(needs, brief):
    """Two independent looks, a third where they differ. Returns verdicts and which needs were not clear-cut."""
    if not needs: return [], []
    a, b = once(needs, brief), once(needs, brief); doubt = [i for i in range(len(needs)) if a[i] != b[i]]
    if doubt:
        c = once(needs, brief); a = [x if x == y else (z if z in (x, y) else "unclear") for x, y, z in zip(a, b, c)]
    return a, doubt
