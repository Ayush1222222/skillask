"""The backup key: used only after the plan refuses, never saved, never above its limit. No model is called."""
import json
import sys
import tempfile
from pathlib import Path

import run

tmp = Path(tempfile.mkdtemp())
(tmp / ".env").write_text('OTHER=1\nANTHROPIC_API_KEY="sk-fake-test"\n', encoding="utf-8")
r = run.Runner("complex", tmp / ".env")
seen = []


def fake(plan_ok):
    def send(prompt, ws, logs, auth):
        seen.append(bool(auth))
        ok = bool(auth) or plan_ok
        return {"status": "ok" if ok else "infra", "infra": None if ok else "rate limit rejected", "wall_s": 1, "charged_usd": 0.01 if ok else 0.0, "skill_files_read": 0}
    return send


r.send = fake(True)
assert r.call("x", tmp, tmp / "l")["billing"] == "plan" and seen == [False]
r.send, seen[:] = fake(False), []
got = r.call("x", tmp, tmp / "l")
assert got["billing"] == "key" and got["status"] == "ok" and seen == [False, True]
r.call("x", tmp, tmp / "l")
assert seen == [False, True, True] and "sk-fake" not in json.dumps(got)
r.key_budget.spent = run.KEY_LIMIT - run.CAP / 2
assert r.call("x", tmp, tmp / "l")["infra"] == "key limit reached" and r.stop.is_set() and len(seen) == 3
bare = run.Runner("complex")
bare.send = fake(False)
assert bare.call("x", tmp, tmp / "l")["billing"] == "plan"
print("key switch ok")
sys.exit(0)
