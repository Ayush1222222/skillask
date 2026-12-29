"""Every app in the voting page opens cleanly and its main button works with the stand-in server."""
import json, re
from pathlib import Path
from playwright.sync_api import sync_playwright
H = Path(__file__).parent; key = json.loads((H / "key.json").read_text())
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome"); pg = b.new_context(viewport={"width": 1360, "height": 860}).new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:120])); pg.goto((H / "vote.html").as_uri())
    for n in range(3):
        ids = pg.eval_on_selector_all("#grid figure", "fs => fs.map(f => f.dataset.id)")
        for i, c in enumerate(ids):
            errs.clear(); pg.click(f"#grid figure:nth-child({i+1}) .open"); pg.wait_for_timeout(900); f = pg.frames[-1]; t = key[c].split("/")[0]
            T = lambda n: f.locator(f'[data-test="{n}"]').first
            click = lambda n: T(n).evaluate("e => e.click()")
            msg = T("message").inner_text() if T("message").count() else ""
            try:
                if t == "supper": click("pick-thai"); T("people").fill("4"); T("name").fill("Ada"); T("email").fill("a@b.co"); click("book"); pg.wait_for_timeout(700); r = T("left-thai").inner_text(timeout=2000), bool(T("ref").inner_text(timeout=2000))
                elif t == "tools": T("who").fill("Mia"); click("borrow"); pg.wait_for_timeout(700); r = T("in-count").inner_text(timeout=2000)
                else: T("voter").fill("Mia"); click("vote"); pg.wait_for_timeout(700); r = T("votes").inner_text(timeout=2000)
            except Exception as e: r = "FAILED " + str(e)[:90]
            print(t, c, "opening message:", repr(msg[:60]), "result:", r, errs); pg.click("#close")
        pg.click("#grid figure:nth-child(1) .rate button:nth-child(3)"); pg.click("#next")
    b.close()
