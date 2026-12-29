"""play.py <out> <arms,comma> <reps> <limit $> [jobs,comma]: Haiku on the key, one fresh folder per run. Transcripts are kept."""
import json, os, random, re, shutil, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).parent; sys.path[:0] = [str(H), "<local>/hard"]
import holdtests as tests
from jobs import J
BARE = {}
import run6, run7
def body(p): t = Path(p).read_text(encoding="utf-8", errors="replace"); return t.split("\n---", 1)[1].split("\n", 1)[1].strip() if t.startswith("---") else t.strip()
def note(job, arm):
    pick = "picks.json"
    if arm.startswith("bare-"): arm, pick = arm[5:], "picks_bare.json"
    if arm == "none": return None
    if arm == "advice": return "Use this guidance for the task.\n\n" + (H / "advice.md").read_text(encoding="utf-8")
    pk = json.loads((H / pick).read_text()); s = next(x[2] for x in pk["picks"] if x[:2] == [job, arm]); 
    if s == "none": return None
    return "Use this guidance for the task.\n\n" + body(pk["github_files"][s] if arm.startswith("github") else f"<local>/{s}.md")
STEP = ("Do this in two steps. Step 1, now: write index.html and style.css, complete, with the whole design. app.js comes in step 2, so don't write it yet.",
        "Do this in two steps. Step 1 is finished: index.html and style.css are in this folder. Step 2, now: read them, then write app.js, complete. Change the other two only where needed.")
def main(out, arms, reps, limit, jobs):
    run6.HERE = H; r = run7.K("<local>/.env", out, {}); mine = lambda: sum(c["charged_usd"] for x in r.runs for c in x["calls"]); start = r.budget.spent - mine()
    def one(j):
        job, arm, rep = j; key = f"{job}/{arm}/{rep}"
        if r.stop.is_set() or any(x["key"] == key for x in r.runs): return
        if r.budget.spent - start > limit or not r.budget.reserve((2 * run7.base.CAP)): r.stop.set(); print("money limit"); return
        root = Path(tempfile.mkdtemp(prefix="job-")); cost = (2 * run7.base.CAP)
        try:
            ws = root / "ws"; ws.mkdir(); text = note(job, arm)
            for f, b in J[job]["files"].items(): (ws / f).parent.mkdir(parents=True, exist_ok=True); (ws / f).write_bytes(b)
            if text:
                (root / "h.json").write_text(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}), encoding="ascii"); (root / "h.py").write_text(f"print(open(r'{root / 'h.json'}').read())", encoding="utf-8"); (ws / ".claude").mkdir()
                (ws / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": f'"{Path(sys.executable).as_posix()}" "{(root / "h.py").as_posix()}"'}]}]}}), encoding="utf-8")
            cs = []
            for n, step in enumerate(STEP):
                cs.append(r.call(J[job]["ask"] + "\n\n" + step, ws, root / f"logs{n}"))
                if cs[-1]["infra"] or cs[-1]["status"] != "ok": break
            c = dict(cs[-1], charged_usd=sum(x["charged_usd"] for x in cs), wall_s=max(x["wall_s"] for x in cs)); (root / "logs").mkdir(); (root / "logs" / "out").write_text("\n".join((root / f"logs{n}" / "out").read_text(encoding="utf-8", errors="replace") for n in range(len(cs))), encoding="utf-8"); cost = c["charged_usd"]; raw = (root / "logs" / "out").read_text(encoding="utf-8", errors="replace"); outside, models = [], set()
            for l in raw.splitlines():
                try: m = json.loads(l)
                except ValueError: continue
                msg = m.get("message") if isinstance(m.get("message"), dict) else {}
                if m.get("type") == "assistant": models.add(msg.get("model"))
                for u in msg.get("content") or [] if m.get("type") == "assistant" else []:
                    if isinstance(u, dict) and u.get("type") == "tool_use":
                        p = u["input"].get("file_path") or u["input"].get("path")
                        if p and os.path.isabs(p) and not os.path.normcase(os.path.realpath(p)).startswith(os.path.normcase(os.path.realpath(ws))): outside.append(p)
            files = {p.relative_to(ws).as_posix(): p.read_text(encoding="utf-8", errors="replace") for p in ws.rglob("*") if p.is_file() and p.relative_to(ws).parts[0] != ".claude"}
            sent = text is None or json.dumps(text[-60:])[1:-1][:40] in raw or json.dumps(json.dumps(text[-60:])[1:-1])[1:-1][:40] in raw
            (H / "transcripts").mkdir(exist_ok=True); (H / "transcripts" / (out + "_" + key.replace("/", "_") + ".jsonl")).write_text(raw, encoding="utf-8")
        finally: r.budget.settle((2 * run7.base.CAP), cost); shutil.rmtree(root, ignore_errors=True)
        if c["infra"]: r.stop.set(); print("stopped", c["infra"]); return
        try: g = tests.grade(job, files)
        except Exception as e: g = [("works", f"NOT GRADED {type(e).__name__}", False)]  # the run and its cost are always saved
        with r.lock: r.runs.append({"key": key, "job": job, "arm": arm, "rep": rep, "status": c["status"], "sent": sent, "outside": outside, "models": sorted(map(str, models)), "files": files, "grade": g, "charged_usd": c["charged_usd"], "calls": [c]}); t = r.path.with_suffix(".tmp"); t.write_text(json.dumps(r.runs, indent=1), encoding="utf-8"); t.replace(r.path)
    todo = []
    for rep in range(int(os.environ.get("FROM", 1)), reps + 1): b = [(j, a, rep) for j in jobs for a in arms]; random.Random(500 + rep).shuffle(b); todo += b
    with ThreadPoolExecutor(3) as pool: list(pool.map(one, todo))
    show(r.runs); print(f"this test ${mine():.3f}, key total ${r.budget.spent:.2f} of ${run7.LIMIT:.0f}")
def show(runs):
    arms = [a for a in ("none", "advice", "ours", "github", "github-new", "bare-none", "bare-advice", "bare-ours", "bare-github") if any(x["arm"] == a for x in runs)]
    print("bad runs:", [(x["key"], x["status"], x["outside"]) for x in runs if x["status"] != "ok" or x["outside"] or not x["sent"]], "| models", {m for x in runs for m in x["models"]}, "| paid by", {str(x["calls"][0].get("paid_by")) for x in runs})
    for job in J:
        rr = [x for x in runs if x["job"] == job]
        if not rr: continue
        print(f"\n{job}: fully good " + ", ".join(f"{a} {sum(all(g[2] for g in x['grade']) for x in rr if x['arm'] == a)}/{sum(x['arm'] == a for x in rr)}" for a in arms))
        for k, n, _ in max((x["grade"] for x in rr), key=len): print(f"   {k:5} {n:52} missed " + ", ".join(f"{a} {sum(any(g[1] == n and not g[2] for g in x['grade']) or not any(g[1] == n for g in x['grade']) for x in rr if x['arm'] == a)}/{sum(x['arm'] == a for x in rr)}" for a in arms))
if __name__ == "__main__":
    a = sys.argv[1:]; main(a[0], a[1].split(","), int(a[2]), float(a[3]), a[4].split(",") if len(a) > 4 else list(J))
