"""Does Claude open a skill named in one line? Right skill against a wrong one, 10 small projects, twice. Hint text comes from SkillGate's own build_hint and arrives by a real prompt hook."""
import json, random, shutil, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).parent; N = Path("<local>/skillgate-next"); sys.path[:0] = [str(H.parent / "hard"), str(N / "src")]
import run6, run7
run6.HERE = H; REG = N / "registry" / "skills"
C = [("python-test-author", "add tests for the price function", {"price.py": "def price(items, code=None):\n    total = sum(i['qty'] * i['cost'] for i in items)\n    if code == 'TEN':\n        total *= 0.9\n    return round(total, 2)\n"}),
 ("dockerfile-hardening", "can you make this Dockerfile smaller and safer", {"Dockerfile": "FROM python:latest\nCOPY . /app\nWORKDIR /app\nRUN pip install -r requirements.txt\nCMD python app.py\n", "requirements.txt": "flask\n", "app.py": "from flask import Flask\napp = Flask(__name__)\n"}),
 ("bash-script-safety", "this backup script broke on a folder with spaces, fix it", {"backup.sh": "#!/bin/bash\nfor f in $(ls $1); do\n  cp $1/$f $2\ndone\nrm -rf $1/tmp\n"}),
 ("sql-query-optimizer", "report.sql takes 40 seconds, speed it up", {"report.sql": "SELECT * FROM orders o WHERE YEAR(o.created_at) = 2026 AND o.customer_id IN (SELECT id FROM customers WHERE country = 'IN') ORDER BY o.created_at;\n", "schema.sql": "CREATE TABLE orders (id bigint primary key, customer_id bigint, created_at timestamp, total numeric);\nCREATE TABLE customers (id bigint primary key, country text);\n"}),
 ("react-perf-audit", "the list lags when I type in the search box", {"List.jsx": "import { useState } from 'react';\nexport default function List({ rows }) {\n  const [q, setQ] = useState('');\n  const shown = rows.filter(r => JSON.stringify(r).includes(q)).sort((a, b) => a.n - b.n);\n  return <><input value={q} onChange={e => setQ(e.target.value)} />{shown.map((r, i) => <Row key={i} row={r} onPick={() => alert(r.n)} />)}</>;\n}\nfunction Row({ row, onPick }) { return <div onClick={onPick}>{row.n} {row.name}</div>; }\n"}),
 ("error-handling-observability", "client.py just dies when the server hiccups and we never know why", {"client.py": "import requests\n\ndef get_user(i):\n    try:\n        return requests.get('https://api.example.com/users/%s' % i).json()\n    except:\n        pass\n"}),
 ("db-migration-safety", "write the migration to rename users.name to full_name, the table has 20 million rows and the site stays up", {"migrations/001_init.sql": "CREATE TABLE users (id bigserial primary key, name text, email text);\n"}),
 ("typescript-strictness", "get rid of the any types in cart.ts", {"cart.ts": "export function total(items: any): any {\n  return items.reduce((s: any, i: any) => s + i.qty * i.price, 0);\n}\nexport const load = async (id: any) => (await fetch('/cart/' + id)).json() as any;\n"}),
 ("accessibility-audit", "is this modal ok for screen readers? fix what isn't", {"modal.html": "<div class='modal'><div onclick='closeIt()'>x</div><img src='sale.png'><input placeholder='Email'><div class='btn' onclick='send()'>Join</div></div>\n"}),
 ("github-actions-ci", "our CI takes forever and reruns everything, sort it out", {".github/workflows/ci.yml": "on: [push, pull_request]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@master\n      - run: npm install\n      - run: npm test\n", "package.json": '{"name":"shop","scripts":{"test":"jest"}}\n'})]
if sys.argv[1] == "prepare":  # run with the router's .venv
    from router.config import RouterConfig
    from router.engine import build_index, load_skill, route
    from skillgate.hooks import build_hint
    tmp = Path(tempfile.mkdtemp(prefix="hp-")); cfg = RouterConfig(home=tmp, registry_dir=REG, log_dir=tmp / "l", cache_dir=tmp / "c", embeddings="local"); build_index(REG, cfg); out = {}
    for s, ask, files in C:
        g = route(ask, tmp, config=cfg); other = next(c["id"] for c in g.candidates if c["id"] != s); out[s] = {"right": build_hint(load_skill(s, REG)), "wrong": build_hint(load_skill(other, REG)), "other": other}; print(s, "| router:", g.selected_skills, g.hint, "| wrong hint:", other)
    (H / "hints.json").write_text(json.dumps(out, indent=1), encoding="utf-8"); sys.exit()
hints = json.loads((H / "hints.json").read_text(encoding="utf-8")); r = run7.K("<local>/.env", "hint", {})
def one(job):
    n, arm, rep = job; s, ask, files = C[n]; key = f"{s}/{arm}/{rep}"
    if r.stop.is_set() or any(x["key"] == key for x in r.runs): return
    if not r.budget.reserve(run7.base.CAP): r.stop.set(); return
    root = Path(tempfile.mkdtemp(prefix="hint-")); cost = run7.base.CAP
    try:
        ws = root / "ws"; (ws / ".claude").mkdir(parents=True)
        for f, t in files.items(): (ws / f).parent.mkdir(parents=True, exist_ok=True); (ws / f).write_text(t, encoding="utf-8")
        (root / "h.json").write_text(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": hints[s][arm]}}), encoding="utf-8")
        (root / "h.py").write_text(f"print(open(r'{root / 'h.json'}', encoding='utf-8').read())", encoding="utf-8")
        (ws / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": f'"{Path(sys.executable).as_posix()}" "{(root / "h.py").as_posix()}"'}]}]}}), encoding="utf-8")
        c = r.call(ask, ws, root / "logs"); cost = c["charged_usd"]; seen = "SkillGate: the skill" in (root / "logs" / "out").read_text(encoding="utf-8", errors="replace")
    finally: r.budget.settle(run7.base.CAP, cost); shutil.rmtree(root, ignore_errors=True)
    if c["infra"]: r.stop.set(); print("stopped", c["infra"]); return
    with r.lock: r.runs.append({"key": key, "arm": arm, "opened": c["skill_files_read"] > 0, "hint_seen": seen, "status": c["status"], "calls": [c]}); r.path.write_text(json.dumps(r.runs, indent=1), encoding="utf-8")
jobs = [(n, a, k) for k in (1, 2) for n in range(len(C)) for a in ("right", "wrong")]; random.Random(29).shuffle(jobs)
with ThreadPoolExecutor(4) as pool: list(pool.map(one, jobs))
for a in ("right", "wrong"): x = [q for q in r.runs if q["arm"] == a]; print(a, "opened", sum(q["opened"] for q in x), "of", len(x), "hint reached Claude", sum(q["hint_seen"] for q in x), "timeouts", sum(q["status"] == "timeout" for q in x), "opened list", sorted(q["key"] for q in x if q["opened"]))
print(f"key total ${r.budget.spent:.2f}")
