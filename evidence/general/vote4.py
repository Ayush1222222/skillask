"""Blind voting page for results you read, not click: vote4.py. Shows each option's first in-time run, the same way for all."""
import html, json, os, random, re, secrets, shutil, subprocess, sys, tempfile
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H.parent / "frontend_pick"))
from build_vote import picture  # noqa: E402
from check import launch  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from markdown_it import MarkdownIt  # noqa: E402
import checks  # noqa: E402
from briefs3 import FILE  # noqa: E402
ASK = {"data": ("a pottery shop's weekly report", "A shop owner runs a script on last week's orders. This is what they see on the screen. How clear and nice is it?"),
       "cli": ("a spending tracker in the terminal", "Somebody notes what they spend by typing short commands. This is what they see. How clear and nice is it to use?"),
       "readme": ("the guide for a small program", "Somebody who has never seen this program reads its guide. How clear and nice is it?")}
SHOW = {"data": [["orders.csv", "clean.csv"]],
        "cli": [[], ["add", "4.50", "food", "coffee with Sam"], ["add", "32", "travel", "train to Leeds"], ["add", "11.25", "food"], ["list"], ["total"], ["remove", "2"], ["remove", "9"], ["add", "abc", "food"], ["list"]]}
TERM = "body{margin:0;background:#12161c;color:#e6e9ee;padding:28px 32px}pre{font:16px/1.5 'Cascadia Mono',Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;margin:0}b{color:#7fd1b9;font-weight:400}"
DOC = "body{margin:0;background:#fff;color:#1f2328;font:16px/1.6 'Segoe UI',system-ui,sans-serif}main{max-width:820px;margin:auto;padding:28px 24px;overflow-wrap:anywhere}h1,h2{border-bottom:1px solid #d1d9e0;padding-bottom:6px}code{background:#eff1f3;border-radius:5px;padding:2px 5px;font:14px Consolas,monospace}pre{background:#f6f8fa;border-radius:6px;padding:14px;overflow:auto}pre code{padding:0;background:none}table{border-collapse:collapse;display:block;overflow:auto}td,th{border:1px solid #d1d9e0;padding:6px 12px;text-align:left}a{color:#0969da}"

def view(src, task):
    if task == "readme":
        t = (src / "README.md").read_text(encoding="utf-8-sig"); body, css = f"<main>{MarkdownIt('commonmark', {'html': False}).enable('table').render(t)}</main>", DOC
    else:
        x = checks.Box(src, task); out = []
        for a in SHOW[task]:
            x.run(FILE[task], *a, PYTHONIOENCODING="utf-8"); line = " ".join(f'"{w}"' if " " in w else w for w in ["python", FILE[task], *a])
            out.append(f"<b>&gt; {html.escape(line)}</b>\n{html.escape((x.out + x.err).replace(str(x.dir), 'C:\\work').rstrip())}\n")
        shutil.rmtree(x.dir, ignore_errors=True); body, css = "<pre>" + "\n".join(out) + "</pre>", TERM
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Result</title><style>{css}</style></head><body>{body}</body></html>'

runs, rng, key, out = json.loads((H / "runs.json").read_text(encoding="utf-8")), random.SystemRandom(), {}, []
(H / "shots").mkdir(exist_ok=True)
with sync_playwright() as p:
    b = launch(p); pg = b.new_page(viewport={"width": 900, "height": 1000})
    for t, (name, ask) in ASK.items():
        pages = []
        for arm in "ABCD":
            ok = sorted(r["rep"] for r in runs if r["task"] == t and r["arm"] == arm and r["status"] == "ok" and r["made"])
            if not ok: print("nothing finished", t, arm); continue
            k = f"{t}/{ok[0]}/{arm}"; code = secrets.token_hex(3); key[code] = k; doc = view(H / "runs" / k, t); shot = H / "shots" / f"{k.replace('/', '_')}.png"
            pg.set_content(doc); pg.screenshot(path=str(shot), full_page=True); pages.append({"id": code, "img": picture(shot), "html": doc})
        rng.shuffle(pages); out.append({"name": name, "app": False, "ask": ask, "pages": pages})
    b.close()
data = json.dumps(out, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\u0021--")
(H / "vote.html").write_text((H.parent / "frontend_pick" / "vote_template.html").read_text(encoding="utf-8").replace("__STORE__", secrets.token_hex(4)).replace("__DATA__", data), encoding="utf-8")
(H / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8"); print(len(key), "results in the vote")
