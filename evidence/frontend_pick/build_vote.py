"""Build the blind voting gallery: build_vote.py main complex --rep 1. Writes vote.html and adds to key.json."""
from __future__ import annotations

import argparse
import base64
import io
import json
import random
import re
import secrets
from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
NAMES = {"pilot": "practice", "bakery": "a bakery's website", "software": "a software product page", "museum": "a museum's website",
         "trip": "an app that splits trip costs", "orders": "an orders screen for a kitchen", "pottery": "a class booking app"}
ORDER = list(NAMES)
# Pages run in a sealed frame, where the browser refuses saved data. This stand-in keeps the apps working.
MEMORY = """<script>(()=>{const m=new Map,s={getItem:k=>m.has(String(k))?m.get(String(k)):null,setItem:(k,v)=>{m.set(String(k),String(v))},removeItem:k=>{m.delete(String(k))},clear:()=>m.clear(),key:n=>[...m.keys()][n]??null,get length(){return m.size}};for(const n of ['localStorage','sessionStorage'])Object.defineProperty(window,n,{value:s,configurable:true})})()</script>"""


def clean(html: str) -> str:
    """Drop comments, where a skill may have signed its work, and add the stand-in for saved data."""
    html = re.sub(r"(<style[^>]*>)(.*?)(</style>)", lambda m: m[1] + re.sub(r"/\*.*?\*/", "", m[2], flags=re.S) + m[3], html, flags=re.S | re.I)
    parts = re.split(r"(<script.*?</script>)", html, flags=re.S | re.I)
    html = "".join(x if i % 2 else re.sub(r"<!--.*?-->", "", x, flags=re.S) for i, x in enumerate(parts))
    with_head = re.sub(r"<head[^>]*>", lambda m: m[0] + MEMORY, html, count=1, flags=re.I)
    return with_head if with_head != html else re.sub(r"(<!doctype[^>]*>)?", lambda m: m[0] + MEMORY, html, count=1, flags=re.I)


def picture(path: Path) -> str:
    im = Image.open(path).convert("RGB")
    im = im.crop((0, 0, im.width, min(im.height, im.width * 5 // 4)))
    im = im.resize((560, round(im.height * 560 / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phases", nargs="+", choices=("pilot", "main", "complex"))
    p.add_argument("--rep", type=int, default=1)
    p.add_argument("--out", default="vote.html")
    args = p.parse_args()
    rng, key, projects = random.SystemRandom(), {}, []
    for phase in args.phases:
        for folder in sorted((f for f in (HERE / "pages" / phase).iterdir() if f.name in NAMES), key=lambda f: ORDER.index(f.name)):
            brief, pages = folder.name, []
            for page in (folder / str(args.rep)).glob("*/index.html"):
                rel = f"{phase}/{brief}/{args.rep}/{page.parent.name}"
                code = secrets.token_hex(3)
                key[code] = rel
                shot = HERE / "shots" / rel
                img = shot / "used.png"
                pages.append({"id": code, "img": picture(img if img.exists() else shot / "desktop.png"), "html": clean(page.read_text(encoding="utf-8"))})
            rng.shuffle(pages)
            ask = (HERE / "briefs" / brief / "simple.txt").read_text(encoding="utf-8").split("\n\n")[0]
            projects.append({"name": NAMES[brief], "app": phase == "complex", "ask": ask, "pages": pages})
    data = json.dumps(projects, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\u0021--")
    store = secrets.token_hex(4)
    out = HERE / args.out
    out.write_text((HERE / "vote_template.html").read_text(encoding="utf-8").replace("__STORE__", store).replace("__DATA__", data), encoding="utf-8")
    keys = HERE / "key.json"
    old = json.loads(keys.read_text(encoding="utf-8")) if keys.exists() else {}
    keys.write_text(json.dumps(old | key, indent=1), encoding="utf-8")
    print(out.name, len(projects), "projects", len(key), "pages", out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
