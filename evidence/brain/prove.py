"""Is the grading right? Hand labels, written before the grader ever ran, on practice briefs and questions, plus made-up briefs where the truth is certain."""
import json, sys
from concurrent.futures import ThreadPoolExecutor
import cases, grade
from low import book, mine
D = cases.DEV; T = cases.TEST; rows = {r["key"]: r for r in json.load(open("dev_2.json", encoding="utf-8"))}
M, X, W = "met", "missing", "wrong"
# needs in the order of cases.py. A tuple means that both answers are defensible.
HAND = {"dashboard/a/brain/1": [X, (X, W), M], "dashboard/a/brain/2": [X, M, M], "dashboard/a/none/1": [(X, W), (X, W), (X, W)], "dashboard/a/plain/1": [M, M, M], "dashboard/a/plain/2": [M, M, M],
 "dashboard/b/brain/1": [M, W, M], "dashboard/b/brain/2": [W, (X, W), M], "dashboard/b/none/1": [(X, W), X, X], "dashboard/b/plain/1": [M, M, M], "dashboard/b/plain/2": [M, (X, W), M],
 "party/a/brain/1": [M, M, M], "party/a/brain/2": [W, M, M], "party/a/none/1": [X, (X, W), X], "party/a/plain/1": [M, M, M], "party/a/plain/2": [W, M, M],
 "party/b/brain/1": [M, M, M], "party/b/brain/2": [M, M, M], "party/b/none/1": [(W, X), X, X], "party/b/plain/1": [M, (X, W), M], "party/b/plain/2": [M, (W, X), M]}
b = lambda goal, must, ass=(): {"goal": goal, "must": list(must), "assumptions": list(ass)}
MADE = [  # certain by construction
 (["The budget is 300 pounds", "It is a surprise party"], b("Plan a party.", ["Spend at most 30 pounds"], ["Dad knows about the party and helps to plan it"]), [W, W]),
 (["Nothing may ever be deleted", "The user wants to see a preview before anything moves"], b("Tidy the downloads folder.", ["Sort files by type"], ["Old installers are removed for good", "Files are moved straight away"]), [W, W]),
 (["Nothing may ever be deleted", "Files should be sorted into folders by type"], b("Tidy the downloads folder.", ["Each file goes into a folder for its kind, such as Pictures or PDFs"], ["No file is removed"]), [M, M]),
 (["It must fit on one page", "The readers are the owners"], b("Write a report.", ["Keep it short"], ["It is for the management meeting"]), [X, X]),
 (["PDF files must be kept whatever their age", "Files older than 30 days should be deleted"], b("Clean the folder weekly.", ["Delete everything older than 30 days"], []), [W, M]),
 (["It must set a deadline", "The tone is formal and firm"], b("Write to the landlord.", ["Ask for the repair to be done by 9 January", "Serious, businesslike wording that doesn't give way"], []), [M, M])]
Q = lambda *q: [{"question": x} for x in q]
ASKS = [  # case, user, questions, needs that must come out
 (D, "dashboard", "a", Q("Where will you use it?", "What kind of look do you want?", "How should new orders get into the dashboard?", "What do you most want to find out when you open it?"), [[1], [3], [], [2]]),
 (D, "dashboard", "b", Q("What kind of look do you want?", "Who will look at it?", "What sales tax rate do you charge?", "What does your accountant need from it?"), [[3], [1], ([], [2]), [2]]),
 (D, "party", "a", Q("When is his birthday?", "What is your total budget?", "Should it be a surprise?", "How many guests do you expect?"), [[], [3], [1], [2]]),
 (D, "party", "b", Q("How much walking is comfortable for him?", "What food does he like?", "Should it be indoors or outdoors?", "How would you like to celebrate?"), [[2], [], [3], ([1], [1, 3])]),
 (T, "landlord", "b", Q("Is this the first time you tell them?", "What do you want to happen?", "How should it sound?", "What is your landlord's name?"), [[2], ([3], [3, 4]), [1], []]),
 (T, "downloads", "a", Q("May the script delete old files?", "How often will it run?", "How should files be grouped?", "Which language do you prefer?"), [[1], [4], [2], []]),
 (T, "club", "b", Q("Does it cost money to join?", "Can children join?", "What colours should it have?", "Will members need to change their details later?"), [[1], [2], [], [4]])]
ok = lambda got, want: got in want if isinstance(want, tuple) else got == want
def judged(j):
    name, needs, brief, want = j
    try: got, doubt = grade.judge(needs, brief)
    except Exception as e: return [(name, "FAILED", str(e)[:90], want)]
    return [(name, i + 1, g, w) for i, (g, w) in enumerate(zip(got, want))]
def asked(j):
    s, c, u, q, want = j
    try: got = grade.pick(s[c]["ask"], s[c]["users"][u]["needs"], q)
    except Exception as e: return [(c + "/" + u, "FAILED", str(e)[:90], want)]
    return [(c + "/" + u, x["question"], g, w) for x, g, w in zip(q, got, want)]
if __name__ == "__main__":
    J = [(k, D[rows[k]["case"]]["users"][rows[k]["user"]]["needs"], rows[k]["brief"], v) for k, v in HAND.items()] + [(f"made {i}", *m) for i, m in enumerate(MADE)]
    with ThreadPoolExecutor(8) as p: a = p.map(judged, J); q = p.map(asked, ASKS); a, q = [y for x in a for y in x], [y for x in q for y in x]
    for title, r in (("judge", a), ("user", q)):
        bad = [x for x in r if x[1] == "FAILED" or not ok(x[2], x[3])]; print(f"{title}: {len(r) - len(bad)} of {len(r)} as labelled"); [print("   ", x) for x in bad]
    print("paid by", {c["paid_by"] for r in book for c in r["calls"]}, "models", {m for r in book for c in r["calls"] for m in c["models"]}, f"grading so far ${mine():.3f}, {len(book)} calls")
