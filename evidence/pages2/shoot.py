"""Pictures that failed the first time: more time, moving parts stopped."""
import json, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import pagetests as T, grade_pages as G
R = [r for r in json.load(open("pages.json", encoding="utf-8")) if r["status"] == "ok"]
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chrome")
    for r in R:
        out = G.H / "shots" / f"pages_{r['key'].replace('/', '_')}_desktop.png"
        if out.exists(): continue
        with tempfile.TemporaryDirectory() as d:
            for n in G.FILES: (Path(d) / n).write_text(r["files"][n], encoding="utf-8")
            with T.site(d) as u:
                c = T.open_ctx(b); p = T.P(c, u)
                try: G.fill(p, r["job"])
                except Exception as e: print(r["key"], "filled only partly:", str(e)[:80].replace("\n", " "))
                p.p.evaluate("scrollTo(0, 0)"); p.wait(600); p.p.screenshot(path=str(out), full_page=True, animations="disabled", timeout=30000); print("ok", r["key"]); c.close()
    b.close()
