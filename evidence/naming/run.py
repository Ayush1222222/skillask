"""run.py texts (router's .venv) | run.py trial|counted | run.py score trial|counted (router's .venv)."""
import difflib, hashlib, json, os, random, re, shutil, sys, tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from jobs import J, T
H = Path(__file__).parent; N = Path("<local>/skillgate-next"); REG = N / "registry" / "skills"; sys.path[:0] = [str(H.parent / "hard"), str(N / "src")]
norm = lambda p: os.path.normcase(os.path.realpath(p)); lines = lambda s: [l.rstrip() for l in s.replace("\r\n", "\n").rstrip().split("\n")]
def frozen():
    for l in (H / "FREEZE.sha256").read_text().splitlines():
        h, f = l.split(maxsplit=1); f = f.lstrip("*"); assert hashlib.sha256((H / f).read_bytes()).hexdigest() == h, f"{f} changed"
def texts():
    from router.config import RouterConfig
    from router.engine import build_index, load_skill, route
    from skillgate.hooks import build_context, build_hint
    from skillgate.verifier import check_files
    tmp = Path(tempfile.mkdtemp(prefix="nm-")); cfg = RouterConfig(home=tmp, registry_dir=REG, log_dir=tmp / "l", cache_dir=tmp / "c", embeddings="local"); build_index(REG, cfg); out, picks = {}, []
    for s, files, real, checks, tiny, edit in J + T:
        k = load_skill(s, REG); out[s] = {"load": build_context(k, enforced=False), "name": build_hint(k), "path": str(k.path)}; ws = tmp / s
        for f, t in files.items(): (ws / f).parent.mkdir(parents=True, exist_ok=True); (ws / f).write_text(t, encoding="utf-8")
        v = check_files([ws / f for f in files], k.verification_rules); bad = [c for c in checks if bool(re.search(c[1], files[c[0]])) == bool(c[2])]
        if edit: assert files[edit[0]].count(edit[1]) == 1, s
        print(s, "rule problems at the start", len(v), "| checks already met", len(bad))
        for kind, m in (("real", real), ("tiny", tiny)): g = route(m, ws, config=cfg); picks.append({"skill": s, "kind": kind, "got": g.selected_skills})
    (H / "texts.json").write_text(json.dumps(out, indent=1), encoding="utf-8"); (H / "router_picks.json").write_text(json.dumps(picks, indent=1), encoding="utf-8")
def play(out, jobs, reps):
    import run6, run7
    run6.HERE = H; r = run7.K("<local>/.env", out, {}); tx = json.loads((H / "texts.json").read_text(encoding="utf-8")); start = sum(c["charged_usd"] for x in r.runs for c in x["calls"]); first = r.budget.spent - start
    def one(job):
        n, kind, arm, rep = job; s, files, real, _, tiny, _ = jobs[n]; key = f"{s}/{kind}/{arm}/{rep}"
        if r.stop.is_set() or any(x["key"] == key for x in r.runs): return
        if r.budget.spent - first > 1.5 or not r.budget.reserve(run7.base.CAP): r.stop.set(); print("money limit"); return
        root = Path(tempfile.mkdtemp(prefix="name-")); cost = run7.base.CAP
        try:
            ws = root / "ws"; ws.mkdir()
            for f, t in files.items(): (ws / f).parent.mkdir(parents=True, exist_ok=True); (ws / f).write_text(t, encoding="utf-8", newline="\n")
            if arm != "none":
                (root / "h.json").write_text(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": tx[s][arm]}}), encoding="ascii"); (root / "h.py").write_text(f"print(open(r'{root / 'h.json'}').read())", encoding="utf-8"); (ws / ".claude").mkdir()
                (ws / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": f'"{Path(sys.executable).as_posix()}" "{(root / "h.py").as_posix()}"'}]}]}}), encoding="utf-8")
            c = r.call(real if kind == "real" else tiny, ws, root / "logs"); cost = c["charged_usd"]; raw = (root / "logs" / "out").read_text(encoding="utf-8", errors="replace"); opened, before, edited = False, False, False
            for l in raw.splitlines():
                try: m = json.loads(l)
                except ValueError: continue
                for u in ((m.get("message") or {}).get("content") or []) if m.get("type") == "assistant" else []:
                    if not isinstance(u, dict) or u.get("type") != "tool_use": continue
                    if u["name"] == "Read" and norm(u["input"].get("file_path", "")) == norm(tx[s]["path"]): opened, before = True, before or not edited
                    if u["name"] in ("Edit", "Write"): edited = True
            got = {p.relative_to(ws).as_posix(): p.read_text(encoding="utf-8", errors="replace") for p in ws.rglob("*") if p.is_file() and p.relative_to(ws).parts[0] != ".claude"}
            seen = arm == "none" or json.dumps(tx[s][arm][:60])[1:-1].replace('"', '') [:20] in raw.replace("\\", "").replace('"', '')
        finally: r.budget.settle(run7.base.CAP, cost); shutil.rmtree(root, ignore_errors=True)
        if c["infra"]: r.stop.set(); print("stopped", c["infra"]); return
        with r.lock: r.runs.append({"key": key, "skill": s, "kind": kind, "arm": arm, "rep": rep, "status": c["status"], "opened": opened, "before": before, "sent": seen, "files": got, "wall_s": c["wall_s"], "calls": [c]}); t = r.path.with_suffix(".tmp"); t.write_text(json.dumps(r.runs, indent=1), encoding="utf-8"); t.replace(r.path)
    todo = []
    for rep in range(1, reps + 1): b = [(n, k, a, rep) for n in range(len(jobs)) for k in ("real", "tiny") for a in ("load", "name", "none")]; random.Random(290 + rep).shuffle(b); todo += b
    with ThreadPoolExecutor(4) as pool: list(pool.map(one, todo))
    print(len(r.runs), "of", len(todo), "runs; message reached Claude", sum(x["sent"] for x in r.runs), "| timeouts", sum(x["status"] != "ok" for x in r.runs), f"| this test ${r.budget.spent - first:.2f}, key total ${r.budget.spent:.2f}")
def score(out, jobs):
    from router.engine import load_skill
    from skillgate.verifier import check_files
    runs = json.loads((H / f"{out}.json").read_text(encoding="utf-8")); by = {j[0]: j for j in jobs}; tmp = Path(tempfile.mkdtemp(prefix="nms-")); rows = []
    for x in runs:
        s, files, _, checks, _, edit = by[x["skill"]]; row = {k: x[k] for k in ("key", "skill", "kind", "arm", "rep", "status", "opened", "before", "wall_s")} | {"usd": x["calls"][0]["charged_usd"]}; got = x["files"]
        if x["kind"] == "real":
            d = tmp / x["key"]; ps = []
            for f, t in got.items(): (d / f).parent.mkdir(parents=True, exist_ok=True); (d / f).write_text(t, encoding="utf-8"); ps.append(d / f)
            row |= {"left": len(check_files(ps, load_skill(s, REG).verification_rules)), "did": sum(bool(re.search(p, got.get(f, ""))) == bool(w) for f, p, w in checks), "of": len(checks)}
        else:
            want = dict(files); 
            if edit: want[edit[0]] = want[edit[0]].replace(edit[1], edit[2])
            row |= {"made": not edit or edit[2] in got.get(edit[0], ""), "extra": sum(l[0] in "+-" and l[:3] not in ("+++", "---") for f in set(want) | set(got) for l in difflib.unified_diff(lines(want.get(f, "")), lines(got.get(f, "")), lineterm="", n=0))}
        rows.append(row)
    (H / f"{out}_scored.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    for a in ("load", "name", "none"):
        q, t = [r for r in rows if r["arm"] == a and r["kind"] == "real"], [r for r in rows if r["arm"] == a and r["kind"] == "tiny"]; mid = lambda z: sorted(z)[len(z) // 2]
        print(f"{a:5} real: opened {sum(r['opened'] for r in q)}/{len(q)} (before editing {sum(r['before'] for r in q)}) rule problems left {sum(r['left'] for r in q)} done {sum(r['did'] for r in q)}/{sum(r['of'] for r in q)} {mid([r['wall_s'] for r in q])}s ${sum(r['usd'] for r in q):.3f} | tiny: opened {sum(r['opened'] for r in t)}/{len(t)} made {sum(r['made'] for r in t)} extra lines {sum(r['extra'] for r in t)} in {sum(r['extra'] > 0 for r in t)} runs {mid([r['wall_s'] for r in t])}s ${sum(r['usd'] for r in t):.3f}")
    c = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r["kind"] == "real": c[r["skill"]][r["arm"]] += r["left"]
    print({s: dict(v) for s, v in c.items()}); print("name leaves more than load in", sum(v["name"] > v["load"] for v in c.values()), "projects, fewer in", sum(v["name"] < v["load"] for v in c.values())); print("tiny opened:", [r["key"] for r in rows if r["kind"] == "tiny" and r["opened"]], "| real not opened:", [r["key"] for r in rows if r["arm"] == "name" and r["kind"] == "real" and not r["opened"]], "| extra:", [(r["key"], r["extra"]) for r in rows if r.get("extra")])
if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "texts": texts()
    elif a[0] == "score": score(a[1], J if a[1] == "counted" else T)
    else:
        if a[0] == "counted": frozen()
        play(a[0], J if a[0] == "counted" else T, 2 if a[0] == "counted" else 1)
