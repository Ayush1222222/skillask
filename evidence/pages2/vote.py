"""Blind voting page: the first finished page of each way and task. vote.html, and key.json (which page is which)."""
import json, re, secrets, random, sys
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H.parent / "frontend_pick"))
from build_vote import clean, picture
from briefs import BRIEFS
NAMES = {"seats": "a cinema's ticket desk", "habits": "a habit calendar", "quiz": "a pub quiz scoreboard for a TV"}
def inline(f):
    h = f["index.html"]; css, js = f["style.css"], f["app.js"].replace("</script", "<\\/script")
    h, a = re.subn(r"<link[^>]*style\.css[^>]*>", lambda m: "<style>" + css + "</style>", h); h, b = re.subn(r"<script[^>]*app\.js[^>]*>\s*</script>", "", h); assert a == 1 and b == 1, (a, b)
    return re.sub(r"</body>", lambda m: "<script" + (" type=module" if re.search(r'type="module"[^>]*app\.js|app\.js[^>]*type="module"', f["index.html"]) else "") + ">" + js + "</script></body>", h, count=1)
R = json.loads((H / "pages.json").read_text(encoding="utf-8")); rng, key, out = random.SystemRandom(), {}, []
for t in BRIEFS:
    pages = []
    for arm in sorted({r["arm"] for r in R}):
        ok = sorted((r for r in R if r["job"] == t and r["arm"] == arm and r["status"] == "ok" and {"index.html", "style.css", "app.js"} <= set(r["files"]) and (H / "shots" / f"pages_{r['key'].replace('/', '_')}_desktop.png").exists()), key=lambda r: r["rep"])
        if not ok: print("no finished page:", t, arm); continue
        r = ok[0]; code = secrets.token_hex(3); key[code] = r["key"]; pages.append({"id": code, "img": picture(H / "shots" / f"pages_{r['key'].replace('/', '_')}_desktop.png"), "html": clean(inline(r["files"]))})
    rng.shuffle(pages); out.append({"name": NAMES[t], "app": True, "ask": BRIEFS[t].split("\n\n")[0], "pages": pages})
data = json.dumps(out, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\u0021--")
(H / "vote.html").write_text((H.parent / "frontend_pick" / "vote_template.html").read_text(encoding="utf-8").replace("__STORE__", secrets.token_hex(4)).replace("__DATA__", data), encoding="utf-8"); (H / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8"); print(len(key), "pages")
