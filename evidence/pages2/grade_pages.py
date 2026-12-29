"""grade_pages.py <out.json...>: hidden tests and pictures for every page not graded yet, few browsers at a time."""
import json, re, sys, tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright
import pagetests as T
H = Path(__file__).parent; FILES = ("index.html", "style.css", "app.js"); NAMES = {"seats": ["Rita Lopes", "Ana Sousa"], "habits": ["Read 10 pages", "Walk outside", "Water the plants"], "quiz": ["The Quizzly Bears", "Agatha Quiztie", "Les Quizerables"]}
def fill(p, task):
    if task == "seats": T.sell(p, "Rita Lopes", "F6", "F7"); T.sell(p, "Ana Sousa", "D3", "D4"); T.pick(p, "G5", "G6")
    if task == "habits":
        for n in NAMES[task]: T.add(p, n)
        p.click("today")
    if task == "quiz":
        T.team(p, *NAMES[task]); T.score(p, "The Quizzly Bears", 5); T.score(p, "Agatha Quiztie", 3)
def one(x):
    key, task, html = x
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        [(Path(d) / n).write_text(html[n], encoding="utf-8") for n in FILES]; b = pw.chromium.launch(channel="chrome"); g = T.grade(b, d, task); err = None
        with T.site(d) as u:
            for w, h, n in ((1280, 900, "desktop"), (390, 844, "phone")):
                c = b.new_context(viewport={"width": w, "height": h})
                try:
                    p = T.P(c, u); fill(p, task); p.p.evaluate("scrollTo(0, 0)"); p.wait(900); p.p.screenshot(path=str(H / "shots" / f"{key.replace('/', '_')}_{n}.png"), full_page=True)
                except Exception as e: err = str(e)[:100]
                c.close()
        b.close(); return key, {"grade": g, "picture": err}
def main(outs):
    f = H / "graded.json"; done = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}; runs = [(o, r) for o in outs for r in json.loads((H / f"{o}.json").read_text(encoding="utf-8"))]
    todo = [(f"{o}/{r['key']}", r["job"], {n: r["files"][n] for n in FILES}) for o, r in runs if r["status"] == "ok" and set(FILES) <= set(r["files"]) and f"{o}/{r['key']}" not in done]
    with ProcessPoolExecutor(3) as p:
        for k, g in p.map(one, todo): done[k] = g; f.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
    S = defaultdict(list)
    for o, r in runs:
        g = done.get(f"{o}/{r['key']}"); S[r["arm"]].append((r, g)); bad = [n for _, n, ok in g["grade"] if not ok] if g else "no page"
        print(r["key"], r["status"], round(r["calls"][0]["wall_s"]), f"${r['charged_usd']:.3f}", len(r["files"].get("index.html", "")), bad, (g or {}).get("picture") or "")
    print("\nway          pages  finished  works      holds      holds fully  $ per page")
    for a, x in S.items():
        G = [g["grade"] for _, g in x if g]; w, h = ([ok for y in G for k, _, ok in y if k == z] for z in ("works", "holds")); print(f"{a:12} {len(x):3}    {len(G):3}      {sum(w):3}/{len(w):3}    {sum(h):3}/{len(h):3}     {sum(all(ok for k, _, ok in y if k == 'holds') for y in G)}/{len(x)}        {sum(r['charged_usd'] for r, _ in x) / len(x):.3f}")
if __name__ == "__main__": main(sys.argv[1:])
