"""run6.py on the user's API key, first and only: run7.py <key-file> <styles> <families> <seeds> <out>. Never more than $13 on the key, over all runs."""
import json, random, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import run6
base, HERE = run6.base, run6.HERE; LIMIT = 13.0  # raised from 10 by the user on 2026-12-29

def on_key():
    """Everything charged to the key so far. Every result file is looked at, whatever its name."""
    total = 0.0
    for p in run6.ROOT.rglob("*.json"):
        if ".venv" in p.parts or "graded" in p.name or p.stat().st_size > 60e6: continue
        try: d = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError): continue
        if isinstance(d, list): total += sum(c.get("charged_usd", 0) for r in d if isinstance(r, dict) for c in (r.get("calls") or []) if isinstance(c, dict) and c.get("billing") == "key")
    return total

class K(run6.R):
    def __init__(self, key_file, out, data):
        super().__init__(out, data); self.budget = base.Budget(LIMIT, on_key())
        for line in Path(key_file).read_text(encoding="utf-8-sig").splitlines():  # held in memory for the child process only
            n, _, v = line.strip().removeprefix("export ").partition("=")
            if n.strip() == "ANTHROPIC_API_KEY": self.key = {"ANTHROPIC_API_KEY": v.strip().strip("\"'")}
        if not self.key: sys.exit("no key in that file")
    def call(self, prompt, ws, logs):
        got = self.send(prompt, ws, logs, self.key) | {"billing": "key"}; text = (logs / "out").read_text(encoding="utf-8", errors="replace")
        init = next((json.loads(l) for l in text.splitlines() if '"subtype":"init"' in l.replace(" ", "")), {}); got["paid_by"] = init.get("apiKeySource"); return got

if __name__ == "__main__":
    kf, styles, families, seeds, out = sys.argv[1], sys.argv[2], sys.argv[3].split(","), [int(s) for s in sys.argv[4].split(",")], sys.argv[5]
    data = json.loads((HERE / f"{out}_data.json").read_text(encoding="utf-8")); rng, r, jobs = random.Random(base.SEED), K(kf, out, data), []
    for s in seeds:
        block = [(f, v, s, y) for f in families for v in ("hard",) for y in styles]; rng.shuffle(block); jobs += block
    with ThreadPoolExecutor(4) as pool: list(pool.map(r.one, jobs))
    print(f"on the key so far ${r.budget.spent:.2f} of ${LIMIT:.0f}; paid by {sorted({str(c.get('paid_by')) for x in r.runs for c in x['calls'] if c.get('billing') == 'key'})}"); sys.exit(3 if r.stop.is_set() else 0)
