"""Claude calls on the user's key. The key stays in memory and goes only into the child process. Every charge is saved in a *_spend.json that counts towards the $10."""
import json, subprocess, sys, tempfile, threading
from pathlib import Path
H = Path(__file__).parent; sys.path[:0] = [str(H.parent / "hard"), str(H.parent / "benchmarks")]
import run7
from bench_proc import find_claude
from eval_e2e import experiment_env
KEY = {}
for line in Path("<local>/.env").read_text(encoding="utf-8-sig").splitlines():
    n, _, v = line.strip().removeprefix("export ").partition("=")
    if n.strip() == "ANTHROPIC_API_KEY": KEY = {"ANTHROPIC_API_KEY": v.strip().strip("\"'")}
if not KEY: sys.exit("no key in that file")
lock, spent = threading.Lock(), run7.on_key()
def text(prompt, model, name, cap=.4):
    """One answer without tools."""
    global spent
    if spent + cap > run7.LIMIT: sys.exit("money limit")
    with tempfile.TemporaryDirectory() as d:
        p = subprocess.run([find_claude(), "-p", "--model", model, "--effort", "low", "--setting-sources", "project", "--strict-mcp-config", "--tools", "", "--no-session-persistence", "--output-format", "json", "--max-budget-usd", str(cap)], input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=d, env=experiment_env(**KEY), timeout=120)
    r = json.loads(p.stdout)
    with lock:
        spent += r["total_cost_usd"]; f = H / f"{name}_spend.json"; old = json.loads(f.read_text()) if f.exists() else []
        f.write_text(json.dumps(old + [{"calls": [{"charged_usd": r["total_cost_usd"], "billing": "key", "model": model}]}]))
    if r.get("is_error"): raise RuntimeError(str(r.get("subtype")) + " " + str(r.get("result"))[:200])
    return r["result"]
