"""Write, label, filter and freeze the 160 messages. Prints counts only."""
import json, random, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import yaml, key
H = Path(__file__).parent; OUT = H / "exam.json"
if OUT.exists(): sys.exit("already made and frozen")
skills = []
for f in sorted(Path("<local>/skills").glob("*.md")):
    d = yaml.safe_load(f.read_text(encoding="utf-8").split("\n---", 1)[0].removeprefix("---"))
    if d.get("kind", "skill") == "skill" and d["id"] != "bold-full-build" and not re.search(r"helper|assistant", d["id"]): skills.append((d["id"], d["description"]))
ALL = "\n".join(f"- {i}: {t}" for i, t in skills); ids = {i for i, _ in skills}; rng = random.Random(29)
STYLE = "Mix careful writers with hurried ones: typos, no capitals, slang, non-native English. Never name a skill and don't copy its wording. Reply with only a JSON array."
NONE = {"chat": "chat during a work session: status questions, approvals, thanks, complaints, changing plans, money and time, asking what something means",
 "other": "requests for real work that none of the skills covers, in software and outside it: renaming things, installing or upgrading tools, moving files, game logic, maths, spreadsheets, travel, music, study plans",
 "ramble": "long rambling messages of 40 to 90 words from a non-technical founder to a coding assistant. They mention words like test, price, api, query, cache, page, docker or release in passing but ask for nothing the skills do",
 "near": "small questions and tiny jobs that mention the same technologies as the skills but don't need them: what does this error mean, where is this file, which version do we use, change this one value, show me the last lines of a log, is this port taken"}
jobs = []
for m in ("haiku", "sonnet"):
    for part in (skills[::2], skills[1::2]):
        l = "\n".join(f"- {i}: {t}" for i, t in part)
        jobs.append((m, "need", f'These are skills for a coding assistant:\n{l}\n\nFor each skill write 3 messages a real developer would type where exactly that skill is clearly the right help: two of 4 to 12 words and one of 20 to 70 words. {STYLE} Items: {{"prompt": "...", "skill": "id"}}'))
    for t, what in NONE.items(): jobs.append((m, t, f'These are skills for a coding assistant:\n{ALL}\n\nWrite 16 messages that should trigger NONE of these skills: {what}. {"" if t == "ramble" else "Vary length from 3 to 40 words. "}{STYLE} Items: {{"prompt": "..."}}'))
def arr(s): return json.loads(re.search(r"\[.*\]", s, re.S)[0])
def write(j):
    for go in range(2):
        try: return [{"prompt": x["prompt"], "skill": x.get("skill") if j[1] == "need" else None, "kind": j[1], "by": j[0]} for x in arr(key.text(j[2], j[0], "exam"))]
        except (ValueError, TypeError, KeyError): continue
    return []
with ThreadPoolExecutor(6) as pool: rows = [x for g in pool.map(write, jobs) for x in g]
rows = [r for r in rows if r["skill"] is None or r["skill"] in ids]; print("written", len(rows))
W = lambda s: set(re.findall(r"[a-z0-9]+", s.lower()))
old = [W(r["prompt"]) for f in Path("<local>/abstain").glob("*.json") for r in json.loads(f.read_text(encoding="utf-8"))]
sys.path.insert(0, "<local>/benchmarks"); import eval_common
suite = eval_common.load_suite(); old += [W(i["prompt"]) for v in suite.values() if isinstance(v, list) for i in v if isinstance(i, dict) and "prompt" in i]
print("earlier messages compared with", len(old)); kept = []
rng.shuffle(rows)
for r in rows:
    w = W(r["prompt"])
    if w and all(len(w & o) / len(w | o) < .6 for o in old): kept.append(r); old.append(w)
print("not close to an earlier one", len(kept))
def label(b):
    q = "\n".join(f"{n}. {json.dumps(r['prompt'], ensure_ascii=False)}" for n, r in enumerate(b))
    for go in range(2):
        try: a = {int(x["n"]): x["skill"] for x in arr(key.text(f'These are skills for a coding assistant:\n{ALL}\n\nFor each message below, name the one skill whose instructions would clearly help with what it asks. Say "none" if the message is chat, a small question, a tiny job or work the skills don\'t cover. Say "unsure" if two skills fit equally or it is not clear.\n\n{q}\n\nReply with only a JSON array, one item per message: {{"n": 0, "skill": "id, none or unsure"}}', "sonnet", "exam"))}; return [a.get(n) for n in range(len(b))]
        except (ValueError, TypeError, KeyError): continue
    return [None] * len(b)
parts = [kept[i:i + 40] for i in range(0, len(kept), 40)]
with ThreadPoolExecutor(6) as pool: labels = [x for g in pool.map(label, parts) for x in g]
good = [r for r, l in zip(kept, labels) if l == (r["skill"] or "none")]; print("label agrees", len(good), "of", len(kept), "need", sum(bool(r["skill"]) for r in good))
short = lambda r: len(r["prompt"].split()) <= 12
by = {}
for r in good:
    if r["skill"]: by.setdefault(r["skill"], []).append(r)
need = []
while len(need) < 80 and any(by.values()):
    for s in sorted(by):
        if by[s] and len(need) < 80: by[s].sort(key=lambda r: not short(r) if len(need) % 5 < 3 else short(r)); need.append(by[s].pop(0))
none = [r for t in NONE for r in [x for x in good if x["kind"] == t][:20]]
none += [x for x in good if not x["skill"] and x not in none][:80 - len(none)]
exam = need + none[:80]; rng.shuffle(exam); OUT.write_text(json.dumps(exam, indent=1, ensure_ascii=False), encoding="utf-8")
from collections import Counter
print("frozen", len(exam), "need", len(need), "short", sum(map(short, need)), "skills", len({r["skill"] for r in need}), Counter(r["kind"] for r in exam), Counter(r["by"] for r in exam), "key total", round(key.spent, 2))
