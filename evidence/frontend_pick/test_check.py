"""Prove the checker: a good page passes all 12 checks, each broken page fails only its own. Everything runs twice."""
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

from check import CHECKS, check, launch

GOOD = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Tidewell</title>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:wght@400;700&display=swap" rel="stylesheet">
<style>body{margin:0;font:17px/1.5 Fraunces,serif;color:#123;background:#fff}main,nav{padding:20px}.s{opacity:0;transition:opacity .3s}.s.in{opacity:1}.t{overflow-x:auto}.t div{width:900px}
a:focus-visible,button:focus-visible{outline:3px solid #a30}</style></head><body><nav><a href="#book">Book</a></nav><main><h1>Tidewell</h1><p>Swimming in Bristol, £18, Monday &amp; Thursday.</p>
<h2 class="s">Lessons</h2><div class="t" tabindex="0" role="region" aria-label="Times"><div>A wide table that scrolls inside its own box</div></div>
<h2 id="book">Book</h2><p><a href="mailto:swim@tidewell.example">swim@tidewell.example</a></p><button type="button">Show times</button></main>
<script>const o=new IntersectionObserver(x=>x.forEach(e=>e.isIntersecting&&e.target.classList.add('in')));document.querySelectorAll('.s').forEach(e=>o.observe(e))</script></body></html>"""
FACTS = [["tidewell"], ["bristol"], ["£18"], ["monday"], ["thursday"], ["swim@tidewell.example"]]
BAD = {
    "loads": ("</body>", "<script>nope()</script></body>"),
    "loads/outside": ("</main>", '<p style="background:url(https://example.com/x.png)">Pool</p></main>'),
    "loads/font": ("family=Fraunces:wght@400;700", "family=Not+A+Font"),
    "phone_setup": ('<meta name="viewport" content="width=device-width, initial-scale=1">', ""),
    "fits_phone": ("</main>", '<p style="width:600px">Wide</p></main>'),
    "fits_phone/clipped": ("</main>", '<style>html,body{overflow-x:clip}</style><p style="white-space:nowrap">A long line of words that never wraps and is cut off at the edge of a phone</p></main>'),
    "fits_desktop": ("</main>", '<style>@media(min-width:1000px){.w{width:2000px}}</style><p class="w">Wide</p></main>'),
    "contrast": ("</main>", '<p style="color:#ccc">Faint words</p></main>'),
    "accessible": ("</main>", '<input type="text"></main>'),
    "one_main_heading": ("<h2 id", "<h1>Second</h1><h2 id"),
    "links_work": ('href="#book"', 'href="#nowhere"'),
    "links_work/dead": ('href="#book"', 'href="#"'),
    "keyboard_focus": ("</main>", '<style>button:focus-visible{outline:none}</style></main>'),
    "readable_size": ("</main>", '<p style="font-size:10px">Small print</p></main>'),
    "facts": ("£18", "a fair price"),
    "finished": ("</main>", "<p>Lorem ipsum here</p></main>"),
    "finished/hidden": ("</main>", '<h2 style="opacity:0">Never shown</h2></main>'),
}


def one(item):
    name, html = item
    with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
        f = Path(d) / "index.html"
        f.write_text(html, encoding="utf-8")
        b = launch(p)
        res = check(b, f, FACTS)
        b.close()
    return name, res


if __name__ == "__main__":
    pages = {"good": GOOD}
    for k, (old, new) in BAD.items():
        assert GOOD.count(old) == 1, k
        pages[k] = GOOD.replace(old, new)
    assert {k.split("/")[0] for k in BAD} == set(CHECKS)
    with ProcessPoolExecutor(5) as pool:
        got = list(pool.map(one, [*pages.items()] * 2))
    n, wrong = len(pages), 0
    for (name, a), (_, b) in zip(got[:n], got[n:]):
        want = set() if name == "good" else {name.split("/")[0]}
        ok = set(a["fails"]) == want and a == b
        wrong += not ok
        print("ok  " if ok else "BAD ", name, a["fails"], "" if a == b else f"UNSTABLE {b['fails']}")
    print(f"{n} pages twice, {wrong} wrong")
    sys.exit(bool(wrong))
