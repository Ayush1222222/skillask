"""Test every app not graded yet, take its picture, print the table."""
import json, sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright
import tests
HERE = Path(__file__).parent
def one(key):
    task, src = key.split("/")[0], HERE / "apps" / key
    if len(list(src.glob("*.*"))) < 2: return key, {"refused": "files missing"}
    bad = tests.risky((src / "server.py").read_text(encoding="utf-8", errors="replace"))
    if bad: return key, {"refused": f"not run, uses {bad}"}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome"); got = tests.grade(b, src, task); a = None
        try:
            a = tests.App(src, b).open()
            for n, w in (("desktop", 1280), ("phone", 390)):
                a.p.set_viewport_size({"width": w, "height": 900}); a.p.wait_for_timeout(400); a.p.screenshot(path=str(HERE / "shots" / f"{key.replace('/', '_')}_{n}.png"), full_page=True)
        except Exception as e: got["picture"] = str(e)[:100]
        finally:
            if a: a.close()
        b.close()
    return key, got
if __name__ == "__main__":
    (HERE / "shots").mkdir(exist_ok=True)
    f = HERE / "auto.json"; done = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    runs = json.loads((HERE / "results.json").read_text(encoding="utf-8")); todo = [r["key"] for r in runs if r["status"] != "infra" and r["key"] not in done]
    with ProcessPoolExecutor(5) as pool: done |= dict(pool.map(one, todo))
    f.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
    T = defaultdict(lambda: [0] * 6)
    for r in runs:
        if r["key"] not in done: continue
        g, t = done[r["key"]], T[(r["task"], r["arm"])]; w, h = ([v == "" for v in g.get(k, {}).values()] for k in ("works", "holds")); n = tests.TESTS[r["task"]]
        fin = r["status"] == "ok"; t[0] += 1; t[1] += fin; t[2] += sum(w); t[3] += len(n["works"]); t[4] += fin and len(h) > 0 and all(h); t[5] += fin and len(h) > 0 and all(h) and all(w)
        if "-v" in sys.argv: print(r["key"], r["status"], r["wall_s"], g.get("refused", ""), {k: v for x in ("works", "holds") for k, v in g.get(x, {}).items() if v})
    print("task     option      runs in-time  features   reliable  everything")
    for (task, arm), t in sorted(T.items()): print(f"{task:8} {arm:12} {t[0]}    {t[1]}      {t[2]:2}/{t[3]:2}      {t[4]}/{t[0]}      {t[5]}/{t[0]}")
