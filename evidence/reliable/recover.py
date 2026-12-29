"""Rebuild runs from saved transcripts: replays Claude's Write and Edit steps that succeeded."""
import json, re, sys
from pathlib import Path
import holdtests as T
from jobs import J
H = Path(__file__).parent; out = H / "screen.json"; assert not out.exists() or json.loads(out.read_text()) == []
runs = []
for f in sorted((H / "transcripts").glob("screen_*.jsonl")):
    _, job, arm, rep = f.stem.split("_"); ev = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.startswith("{")]
    init = next(e for e in ev if e.get("subtype") == "init"); root = Path(init["cwd"]); files = {k: b.decode("utf-8", "replace") for k, b in J[job]["files"].items()}; bad = set(); todo = []; outside = []; models = set()
    for e in ev:
        c = (e.get("message") or {}).get("content") if isinstance(e.get("message"), dict) else None
        if e.get("type") == "assistant": models.add(e["message"].get("model"))
        for u in c if isinstance(c, list) else []:
            if u.get("type") == "tool_result" and u.get("is_error"): bad.add(u["tool_use_id"])
            if u.get("type") == "tool_use":
                todo.append(u); p = u["input"].get("file_path") or u["input"].get("path")
                if p and Path(p).is_absolute() and root.name not in str(p) + "": outside.append(p)
                if p and Path(p).is_absolute() and root.parent.name not in p: outside.append(p)
    for u in todo:
        if u["id"] in bad or u["name"] not in ("Write", "Edit"): continue
        p = u["input"]["file_path"].replace("\\", "/"); k = p.split(root.parent.name + "/ws/")[-1]
        if u["name"] == "Write": files[k] = u["input"]["content"]
        else: assert u["input"]["old_string"] in files[k], (f.name, k); files[k] = files[k].replace(u["input"]["old_string"], u["input"]["new_string"], -1 if u["input"].get("replace_all") else 1)
    res = next(e for e in ev if e.get("type") == "result"); runs.append({"key": f"{job}/{arm}/{rep}", "job": job, "arm": arm, "rep": int(rep), "status": "error" if res.get("is_error") else "ok", "sent": True, "outside": outside, "models": sorted(models), "files": files, "recovered": True, "calls": [{"billing": "key", "paid_by": init.get("apiKeySource"), "charged_usd": res["total_cost_usd"]}]})
out.write_text(json.dumps(runs), encoding="utf-8"); print(len(runs), "rebuilt, cost", round(sum(r["calls"][0]["charged_usd"] for r in runs), 3))  # cost is on the books before grading
from concurrent.futures import ThreadPoolExecutor
def g(r): r["grade"] = T.grade(r["job"], r["files"])
with ThreadPoolExecutor(4) as p: list(p.map(g, runs))
out.write_text(json.dumps(runs, indent=1), encoding="utf-8")
