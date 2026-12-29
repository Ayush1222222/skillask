"""Click through a voting gallery as a person would, on desktop and phone: test_vote.py vote.html"""
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent.parent / "frontend_pick"))
from check import launch

HERE = Path(__file__).parent
target = HERE / sys.argv[1]
raw, keys = target.read_text(encoding="utf-8"), json.loads((HERE / "key.json").read_text(encoding="utf-8"))
leaks = re.findall(r"impeccable\.|hallmark|taste-skill|ui-ux-pro|frontend-design|skill-maker|SkillGate|Holds up", re.sub(r"base64,[\w+/=]+", "", raw), re.I)
with sync_playwright() as p:
    b = launch(p)
    for w, h in ((1360, 860), (390, 780)):
        pg = b.new_context(viewport={"width": w, "height": h}).new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(target.as_uri())
        total, want = int(re.search(r"of (\d+)", pg.inner_text("#n"))[1]), {}
        for n in range(total):
            assert pg.is_disabled("#next")
            ids = pg.eval_on_selector_all("#grid figure", "fs => fs.map(f => f.dataset.id)")
            want |= dict.fromkeys(ids, "-")
            pg.wait_for_timeout(200)
            pg.screenshot(path=str(HERE / "shots" / f"vote_{w}_{n + 1}.png"))
            pg.click("#grid figure:nth-child(2) .rate button:nth-child(1)")
            pg.click("#grid figure:nth-child(3) .rate button:nth-child(4)")
            pg.click("#grid figure:nth-child(3) .rate button:nth-child(4)")  # a second tap takes it back
            pg.click("#grid figure:nth-child(1) .open")
            pg.wait_for_timeout(700)
            assert len(pg.frames[-1].evaluate("document.body.innerText")) > 50, "full page is empty"
            if n == 0:
                pg.screenshot(path=str(HERE / "shots" / f"vote_{w}_open.png"))
            pg.click("#size")
            pg.click("#big-rate button:nth-child(5)")
            pg.click("#close")
            want[ids[0]], want[ids[1]] = "5", "1"
            if n == 0:
                pg.reload()  # picks survive closing the page
                assert f"2 of {len(ids)} scored" in pg.inner_text("#count")
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), "sideways scroll"
            pg.click("#next")
        got = dict(x.split() for x in pg.input_value("#out").splitlines())
        assert got == want and all(k in keys for k in got) and not errors, errors
        pg.context.close()
    b.close()
print(f"vote page ok, {total} projects; skill names leaked: {leaks}")
