"""Haiku on the user's key, for pretend users and grading only. Every charge is saved; stops at $1 for this folder and $13 on the key."""
import json, os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
sys.path[:0] = ["<local>/src", "<local>/hard", "<local>/benchmarks"]
from skillgate import brain as B
import run7
HERE = Path(__file__).parent; BOOK = HERE / "key_calls.json"; MODEL, CAP, HERE_LIMIT = "claude-haiku-5-5", 0.05, 1.0
lock = threading.Lock(); other = None; held = 0.0
book = json.loads(BOOK.read_text(encoding="utf-8")) if BOOK.exists() else []
class MoneyLimit(RuntimeError): pass
def _key():
    for line in Path("<local>/.env").read_text(encoding="utf-8-sig").splitlines():
        n, _, v = line.strip().removeprefix("export ").partition("=")
        if n.strip() == "ANTHROPIC_API_KEY": return v.strip().strip("\"'")
    raise RuntimeError("no key in the file")
def mine(): return sum(c["charged_usd"] for r in book for c in r["calls"])
def ask(system, body, schema, what):
    global other, held
    with lock:
        if other is None: other = run7.on_key() - mine()
        if mine() + held + CAP > HERE_LIMIT or other + mine() + held + CAP > run7.LIMIT: raise MoneyLimit("money limit")
        held += CAP
    d = Path(tempfile.mkdtemp(prefix="low-")); cost, paid, models = CAP, None, []
    try:
        (d / "s.md").write_text(system, encoding="utf-8")
        p = subprocess.run([B._claude(), "-p", "--model", MODEL, "--effort", "medium", "--system-prompt-file", str(d / "s.md"), "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence", "--max-budget-usd", str(CAP), "--verbose", "--output-format", "stream-json", "--json-schema", json.dumps(schema)],
            input=json.dumps(body, ensure_ascii=False, indent=1), capture_output=True, text=True, encoding="utf-8", cwd=d, env=B.plan_env() | {"ANTHROPIC_API_KEY": _key()}, timeout=120)
        ev = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
        paid = next((e.get("apiKeySource") for e in ev if e.get("subtype") == "init"), None); r = next((e for e in ev if e.get("type") == "result"), {})
        cost = r.get("total_cost_usd", CAP); models = sorted(r.get("modelUsage") or {})
        if r.get("is_error") or not isinstance(r.get("structured_output"), dict): raise RuntimeError("no usable answer from the small model")
        return r["structured_output"]
    finally:
        shutil.rmtree(d, ignore_errors=True)
        with lock:
            held -= CAP; book.append({"calls": [{"billing": "key", "charged_usd": cost, "paid_by": paid, "models": models, "what": what}]}); BOOK.write_text(json.dumps(book), encoding="utf-8")
