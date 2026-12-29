import json, re, sys
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H.parent / "frontend_pick"))
from check import launch
from playwright.sync_api import sync_playwright
raw = (H / "vote.html").read_text(encoding="utf-8"); key = json.loads((H / "key.json").read_text())
print("names leaked:", re.findall(r"skill|/[ABCD]\b|Holds up", raw, re.I), "| cancelled:", raw.count("cancelled"), "| tracebacks:", raw.count("Traceback"))
with sync_playwright() as p:
    b = launch(p)
    for w, h in ((1360, 860), (700, 800), (390, 780)):
        pg = b.new_context(viewport={"width": w, "height": h}).new_page(); e = []; pg.on("pageerror", lambda x: e.append(str(x))); pg.goto((H / "vote.html").as_uri())
        for i, c in enumerate(key): pg.click(f'#{chr(92)}3{c[0]} {c[1:]} button[data-v="{i % 5 + 1}"]' if c[0].isdigit() else f'#{c} button[data-v="{i % 5 + 1}"]')
        pg.reload(); got = dict(l.split() for l in pg.input_value("#out").splitlines()); assert got == {c: str(i % 5 + 1) for i, c in enumerate(key)} and not e, (got, e)
        assert "12 of 12" in pg.inner_text("#n") and pg.evaluate("document.documentElement.scrollWidth<=innerWidth"), "layout"; pg.click("#copy"); pg.wait_for_timeout(400); assert pg.inner_text("#copy") == "Copied"
        pg.evaluate("scrollTo(0,0)"); pg.screenshot(path=str(H / f"shots/v5_{w}.png"), full_page=True)
    b.close()
print("ok on three sizes")
