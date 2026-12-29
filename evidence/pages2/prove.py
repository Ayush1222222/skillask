import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright
import pagetests as T, ref
def one(i):
    task, name, html, want = ref.R[i]
    with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
        (Path(d) / "index.html").write_text(html.replace("SPAN", ""), encoding="utf-8"); b = p.chromium.launch(channel="chrome"); got = [n for _, n, ok in T.grade(b, d, task) if not ok]; b.close(); return task, name, sorted(got), sorted(want)
if __name__ == "__main__":
    with ProcessPoolExecutor(3) as p: r = list(p.map(one, range(len(ref.R))))
    for j, n, g, w in r: print("ok   " if g == w else "WRONG", j, "|", n, "|", "" if g == w else f"\n   failed but shouldn't {sorted(set(g) - set(w))}\n   passed but shouldn't {sorted(set(w) - set(g))}")
