"""Twelve builds with Claude Haiku. The program is graded once, as it is. Writes results.json"""
import json, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from skillask import brain as B
from grade import grade
from job import REQUEST, TOOLS
HERE = Path(__file__).resolve().parent
def build(x):
    way, n, message = x
    for _ in range(3):
        d = Path(tempfile.mkdtemp(prefix="build-")); (d / "tools.csv").write_text(TOOLS, encoding="utf-8"); t = time.time()
        r = subprocess.run([B._claude(), "-p", "--model", "claude-haiku-5-5", "--tools", "Read,Write,Edit", "--permission-mode", "acceptEdits", "--setting-sources", "", "--strict-mcp-config",
            "--no-session-persistence", "--output-format", "json"], input=message, capture_output=True, text=True, encoding="utf-8", cwd=d, env=B.plan_env(), timeout=400)
        try: ok = not json.loads(r.stdout).get("is_error")
        except ValueError: ok = False
        if ok: break
    keep = HERE / "programs" / f"{way}{n}"; keep.mkdir(parents=True, exist_ok=True)
    if (d / "loans.py").is_file(): (keep / "loans.py").write_bytes((d / "loans.py").read_bytes())
    return {"way": way, "n": n, "finished": ok, "seconds": round(time.time() - t)}
if __name__ == "__main__":
    talks = json.loads((HERE / "talks.json").read_text(encoding="utf-8"))
    jobs = [(w, t["n"], REQUEST if w == "plain" else t[w]) for t in talks for w in ("plain", "fixed", "custom")]
    with ThreadPoolExecutor(6) as p: r = list(p.map(build, jobs))
    for x in r: f = HERE / "programs" / f"{x['way']}{x['n']}" / "loans.py"; x["checks"] = grade(f) if f.is_file() else {}
    (HERE / "results.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    for w in ("plain", "fixed", "custom"):
        a = [x for x in r if x["way"] == w]; print(w, sum(sum(x["checks"].values()) for x in a), "of 32", {k: sum(x["checks"].get(k, False) for x in a) for k in ("works", "count", "desks", "damage", "length", "most", "late", "names")}, [(x["finished"], x["seconds"]) for x in a])
