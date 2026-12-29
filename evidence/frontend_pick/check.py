"""Deterministic page checks. check.py <page.html> <facts.json>  or  check.py --shots <page.html> <folder>"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import axe_playwright_python
from playwright.sync_api import sync_playwright

AXE = (Path(axe_playwright_python.__file__).parent / "axe.min.js").read_text(encoding="utf-8")
FONTS = ("https://fonts.googleapis.com/", "https://fonts.gstatic.com/")
CHECKS = ("loads", "phone_setup", "fits_phone", "fits_desktop", "contrast", "accessible", "one_main_heading",
          "links_work", "keyboard_focus", "readable_size", "facts", "finished")

HELPERS = """
window.__vis = (e, dim) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
  if (r.width < 2 || r.height < 2 || s.visibility !== 'visible' || s.display === 'none') return false;
  if (/inset\\(50%|rect\\(0/.test(s.clipPath + s.clip)) return false;
  if (!dim) for (let n = e; n && n.nodeType === 1; n = n.parentElement) if (+getComputedStyle(n).opacity < 0.1) return false;
  return true; };
window.__own = e => [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.data).join('').trim();
"""
OVERFLOW = """() => { const w = document.documentElement.clientWidth, bad = [];
  if (document.scrollingElement.scrollWidth > w + 1) bad.push('scrolls sideways ' + document.scrollingElement.scrollWidth);
  for (const e of document.body.querySelectorAll('*')) {
    const t = __own(e); if (!t || !__vis(e) || e.closest('svg,[aria-hidden=true]')) continue;
    let held = false;
    for (let n = e; n && n !== document.body; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (s.overflowX !== 'visible') { held = true; break; }
      if (s.position === 'fixed') { held = true; break; } }
    if (held) continue;
    const g = document.createRange(); g.selectNodeContents(e);
    const r = g.getBoundingClientRect();
    if (r.right > w + 2 && r.left < w) bad.push('cut off: ' + t.slice(0, 40)); }
  return bad.slice(0, 5); }"""
LOOK = "e => { const s = getComputedStyle(e); const o = s.outlineStyle === 'none' || parseFloat(s.outlineWidth) === 0 ? 'none' : s.outline; return [o, s.boxShadow, s.border, s.backgroundColor, s.color, s.textDecorationLine, s.backgroundImage].join('|'); }"

SLOP = {
    "purple or violet gradient": r"gradient\([^;{}]{0,200}(?:#(?:6366f1|4f46e5|8b5cf6|7c3aed|a855f7|9333ea|667eea|764ba2)\b|\b(?:indigo|violet|purple)\b)",
    "gradient text": r"background-clip\s*:\s*text",
    "Inter or Geist font": r"font-family\s*:\s*[\"']?(?:Inter|Geist)\b(?! Tight)|family=(?:Inter|Geist)(?![+\w])",
    "emoji used as icon": r">\s*[\U0001F300-\U0001FAFF\u2728\u26A1\u2B50\u2705]\uFE0F?\s*<",
    "three equal cards": r"repeat\(\s*3\s*,\s*(?:1fr|minmax\([^)]*\))\s*\)|repeat\(auto-fi[tl]l?\s*,\s*minmax",
    "tracked capital labels": r"\{[^{}]*text-transform\s*:\s*uppercase[^{}]*letter-spacing|\{[^{}]*letter-spacing[^{}]*text-transform\s*:\s*uppercase",
    "cards lift on hover": r":hover\s*\{[^{}]*translateY\(\s*-",
    "pill shapes": r"border-radius\s*:\s*(?:9{2,5}|100|50)px",
    "cream background": r"#(?:f4f1ea|faf7f2|f5f0e8|fbf7f0|f7f3ec|faf6f0|f5f1e8|fdf6ec|f6f1e7|f4efe6|faf8f5)\b",
    "colour stripe on card": r"border-left\s*:\s*[3-6]px\s+solid",
    "stock phrases": r"\b(?:supercharge|unlock the|to the next level|unleash|seamless(?:ly)?|effortless(?:ly)?|elevate your)\b",
    "italic word in heading": r"<h[12][^>]*>(?:(?!</h[12]>).)+<(?:em|i)\b",
}


# prices, percentages, clock times, phone numbers and "500+" style claims
CLAIM = re.compile(r"£\s?\d[\d,.]*\d|£\s?\d|\d[\d,.]*\s?%|\b\d{1,2}[:.]\d\d\b|\b\d{1,2}\s?(?:am|pm)\b|\b0\d{3,4}\s?\d{3}\s?\d{3,4}\b|\b\d[\d,]*\+")


def _norm(s: str) -> str:
    s = re.sub(r"[\s,]", "", s)
    clock = re.fullmatch(r"(\d{1,2})(?:[:.](\d\d))?(?:am|pm)?", s)
    return f"{int(clock[1]) % 12}:{clock[2] or '00'}" if clock else s  # 6pm, 6:00 and 18:00 are the same time


def invented(text: str, request: str) -> list[str]:
    known = {_norm(m) for m in CLAIM.findall(request.lower())}
    return sorted({m for m in CLAIM.findall(text) if _norm(m) not in known})


def _blocked(route, log):
    url = route.request.url
    if url.startswith(("file:", "data:", "blob:")) or url.startswith(FONTS):
        return route.continue_()
    log.append(f"outside file {url[:80]}")
    return route.abort()


def _open(browser, path: Path, width: int, height: int, log: list[str], reduced: bool = True):
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce" if reduced else "no-preference")
    page = ctx.new_page()
    page.route("**/*", lambda r: _blocked(r, log))
    page.on("pageerror", lambda e: log.append(f"script error {str(e)[:100]}"))
    page.on("console", lambda m: log.append(f"console {m.text[:100]}") if m.type == "error" else None)
    page.on("response", lambda r: log.append(f"HTTP {r.status} {r.url[:90]}") if r.status >= 400 else None)
    page.add_init_script(HELPERS)
    page.goto(path.resolve().as_uri(), wait_until="load", timeout=20000)
    page.evaluate("document.fonts.ready.then(() => 1)")
    page.evaluate("""async () => { const step = innerHeight / 2;
      for (let y = 0; y < Math.min(document.documentElement.scrollHeight, 30000); y += step) { scrollTo({top: y, behavior: 'instant'}); await new Promise(r => setTimeout(r, 40)); }
      scrollTo({top: 0, behavior: 'instant'}); }""")
    page.wait_for_timeout(900)
    return page


def check(browser, path: Path, facts: list[list[str]], request: str = "") -> dict:
    html = path.read_text(encoding="utf-8")
    fails: dict[str, list[str]] = {c: [] for c in CHECKS}
    log: list[str] = []
    desk = _open(browser, path, 1440, 900, log)
    fails["fits_desktop"] = desk.evaluate(OVERFLOW)
    info = desk.evaluate("""() => ({ title: document.title.trim(), lang: document.documentElement.lang,
      vp: (document.querySelector('meta[name=viewport]') || {}).content || '',
      h1: [...document.querySelectorAll('h1')].filter(e => __vis(e)).length,
      dim: [...document.querySelectorAll('h1,h2,h3')].filter(e => __vis(e, true) && !__vis(e)).map(e => e.innerText.slice(0, 40)),
      links: [...document.querySelectorAll('a')].filter(a => __vis(a)).map(a => [a.getAttribute('href'), a.innerText.trim().slice(0, 30)]),
      ids: [...document.querySelectorAll('[id],a[name]')].map(e => e.id || e.name),
      text: document.body.innerText + ' ' + [...document.querySelectorAll('a[href]')].map(a => decodeURI(a.getAttribute('href'))).join(' ') })""")
    if "width=device-width" not in info["vp"].replace(" ", ""):
        fails["phone_setup"].append("no phone viewport setting")
    fails["phone_setup"] += [f"no {k}" for k in ("title", "lang") if not info[k]]
    if info["h1"] != 1:
        fails["one_main_heading"].append(f"{info['h1']} main headings")
    for href, label in info["links"]:
        h = (href or "").strip()
        if h in ("", "#") or h.lower().startswith("javascript:"):
            fails["links_work"].append(f"dead link '{label}'")
        elif h.startswith("#") and h[1:] not in info["ids"] and h != "#top":
            fails["links_work"].append(f"no target {h}")
        elif not re.match(r"#|mailto:.+@|tel:[+\d]|https?://", h):
            fails["links_work"].append(f"missing page {h}")
    text = re.sub(r"\s+", " ", info["text"].replace("\u2011", "-").replace("\u2013", "-")).lower()
    fails["facts"] = [f"missing {f[0]}" for f in facts if not any(x.replace("\u2011", "-").lower() in text for x in f)]
    filler = re.search(r"lorem ipsum|dolor sit|\[(?:your|insert|placeholder|name|image|address)[^\]]*\]|\btodo\b|image placeholder", text)
    if filler:
        fails["finished"].append(f"filler '{filler[0]}'")
    fails["finished"] += [f"invisible heading '{t}'" for t in info["dim"]]
    desk.evaluate(AXE)
    seen = desk.evaluate("axe.run(document, {resultTypes: ['violations']}).then(r => r.violations.map(v => [v.id, v.impact, v.nodes.length, v.nodes[0].target.join(' ')]))")
    phone = _open(browser, path, 360, 740, log)
    fails["fits_phone"] = phone.evaluate(OVERFLOW)
    phone.evaluate(AXE)
    seen += phone.evaluate("axe.run(document, {resultTypes: ['violations']}).then(r => r.violations.map(v => [v.id, v.impact, v.nodes.length, v.nodes[0].target.join(' ')]))")
    for rule, impact, n, where in seen:
        if impact in ("serious", "critical"):
            fails["contrast" if rule.startswith("color-contrast") else "accessible"].append(f"{rule} x{n} {where[:60]}")
    fails["readable_size"] = phone.evaluate("""() => [...document.body.querySelectorAll('*')].filter(e => __own(e) && __vis(e) && !e.closest('[aria-hidden=true]')
      && !e.closest('svg') && parseFloat(getComputedStyle(e).fontSize) < 11.95).map(e => parseFloat(getComputedStyle(e).fontSize).toFixed(1) + 'px: ' + __own(e).slice(0, 30)).slice(0, 5)""")
    desk.add_style_tag(content="*,*::before,*::after{transition:none!important;animation:none!important;scroll-behavior:auto!important}")
    desk.evaluate(f"() => {{ document.activeElement.blur(); window.__look = {LOOK}; window.__was = new Map([...document.querySelectorAll('*')].map(e => [e, __look(e)])); window.__done = new Set(); }}")
    for _ in range(40):
        desk.keyboard.press("Tab")
        got = desk.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body || __done.has(e)) return null; __done.add(e);
          let same = true; for (let n = e, i = 0; n && n !== document.body && i < 3; n = n.parentElement, i++) if (__was.get(n) !== __look(n)) same = false;
          const l = e.id && document.querySelector('label[for="' + CSS.escape(e.id) + '"]'); if (l && __was.get(l) !== __look(l)) same = false;
          return [same, (e.innerText || e.getAttribute('aria-label') || e.tagName).slice(0, 30)]; }""")
        if got is None:
            break
        if got[0]:
            fails["keyboard_focus"].append(f"no focus sign on '{got[1]}'")
    fails["loads"] = sorted(set(log))[:5]
    for p in (desk, phone):
        p.context.close()
    slop = [name for name, rx in SLOP.items() if re.search(rx, html, re.I | re.S)]
    return {"score": sum(not v for v in fails.values()), "of": len(CHECKS),
            "fails": {k: v[:5] for k, v in fails.items() if v}, "slop": slop, "invented": invented(text, request)}


def shots(browser, path: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, w, h in (("desktop", 1280, 800), ("phone", 390, 800)):
        page = _open(browser, path, w, h, [], reduced=True)
        tall = page.evaluate("document.documentElement.scrollHeight")
        page.screenshot(path=str(out / f"{name}.png"), full_page=True, clip={"x": 0, "y": 0, "width": w, "height": min(tall, 5000)})
        page.context.close()


def launch(p):
    return p.chromium.launch(channel="chrome", headless=True)


if __name__ == "__main__":
    with sync_playwright() as p:
        b = launch(p)
        if sys.argv[1] == "--shots":
            shots(b, Path(sys.argv[2]), Path(sys.argv[3]))
        else:
            print(json.dumps(check(b, Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))), ensure_ascii=False))
        b.close()
