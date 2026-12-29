"""Click through grade.html at one width: test_grade.py <width> <height>."""
import json, re, sys
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H.parent / "frontend_pick"))
from check import launch
from playwright.sync_api import sync_playwright
w, h = int(sys.argv[1]), int(sys.argv[2]); raw = (H / "grade.html").read_text(encoding="utf-8"); key = json.loads((H / "pack_key.json").read_text())
text = re.sub(r"<(script|style)[\s\S]*?</\1>|<svg[\s\S]*?</svg>|<[^>]+>", " ", raw)
print(w, "gives itself away:", re.findall(r"look_first|\bskill\w*|recipe|hard/\d|style [A-E]\b|\.py|\.json|\.csv", text, re.I))
with sync_playwright() as p:
    b = launch(p); pg = b.new_context(viewport={"width": w, "height": h}).new_page(); e = []; pg.on("pageerror", lambda x: e.append(str(x))); pg.goto((H / "grade.html").as_uri()); want = {}
    for i, c in enumerate(key):
        want[c] = [str(i % 5 + 1), str((i + 2) % 5 + 1), str(i % 7)]
        for q, v in enumerate(want[c]): pg.click(f'button[data-c="{c}"][data-q="{q}"][data-v="{v}"]')
    pg.reload(); pg.click("#copy"); pg.wait_for_timeout(400); got = dict((l.split()[0], l.split()[1:]) for l in pg.evaluate("window._s").splitlines())
    assert got == want and not e, (got, e); assert f"{len(key)} of {len(key)}" in pg.inner_text("#n"); print(w, "answers survive a reload and copy correctly; sideways scroll:", pg.evaluate("document.documentElement.scrollWidth>innerWidth"))
    for n, y in enumerate((0, 1)):
        a = pg.locator("article").nth(0 if n == 0 else 5); a.scroll_into_view_if_needed(); a.screenshot(path=str(H / f"shots/g_{w}_{n}.png"))
    b.close()
