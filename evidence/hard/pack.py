"""The page a person grades: pack.py. 12 blind reports, half with mostly right answers and half with mostly wrong ones, picked at random. Key in pack_key.json."""
import html, io, json, random, re, secrets
from pathlib import Path
import pandas as pd
from markdown_it import MarkdownIt
import tasks2 as t
H = Path(__file__).parent; rng = random.SystemRandom(); data, key = (json.loads((H / f"main_{n}.json").read_text(encoding="utf-8")) for n in ("data", "key"))
rows = [r for r in json.loads((H / "main_graded.json").read_text(encoding="utf-8")) if r["report_words"] > 40 and not r["missing"] and all(v is not None for v in r["given"].values())]
def pick(f):
    hi, lo = [r for r in rows if r["family"] == f and r["right"] >= 5], [r for r in rows if r["family"] == f and r["right"] <= 3]
    rng.shuffle(hi); rng.shuffle(lo); n = min(3, len(hi), len(lo)); print(f, "mostly right:", len(hi), "mostly wrong:", len(lo), "using", n, "of each"); return hi[:n] + lo[:n]
def line(v, colour, w=300, h=110):
    s = pd.Series(v); ok = s > -900; lo, hi = s[ok].min(), s[ok].max(); k = (hi - lo) or 1; path, pen = "", "M"
    for i, y in enumerate(s):
        if not ok[i]: pen = "M"; continue
        path += f"{pen}{4 + i * (w - 8) / (len(s) - 1):.1f} {h - 6 - (y - lo) / k * (h - 12):.1f}"; pen = "L"
    return f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="1.3"/>', lo, hi
def charts(f, name):
    d = pd.read_csv(io.StringIO(next(iter(data[name]["files"].values()))), dtype={"shop": str}); out = []
    for n in t.NAMES[f]:
        if f == "sensor": p, lo, hi = line(d[n], "#0b57a4"); out.append(f'<figure><figcaption>Sensor {n}</figcaption><svg viewBox="0 0 300 110" role="img" aria-label="Sensor {n} over eight years">{p}</svg><small>{lo:.0f} to {hi:.0f}, 8 years</small></figure>')
        else:
            g = d[d.shop == n].reset_index(drop=True); a, b = (line(g[c].rolling(4, min_periods=1).mean(), k, h=80) for c, k in (("leaflets", "#94500c"), ("takings", "#12663a")))
            out.append(f'<figure><figcaption>Shop {n}</figcaption><small>Leaflets</small><svg viewBox="0 0 300 80" role="img" aria-label="Leaflet spending, shop {n}">{a[0]}</svg><small>Takings</small><svg viewBox="0 0 300 80" role="img" aria-label="Takings, shop {n}">{b[0]}</svg></figure>')
    return '<div class="charts">' + "".join(out) + "</div>"
HELP = {"sensor": ("Sensors: does a push last?", "Somebody pushes a sensor's reading up by 10 for one week. Two years later, is <b>most</b> of that push still there, or almost <b>none</b>? Look at each line. If it keeps coming back to its usual level (or its usual slope), a push fades: none. If it wanders off and never returns to any level, a push stays: most. Watch out for a sensor that was moved once: the line jumps, then settles again."),
        "leaflets": ("Leaflets: do they bring in money?", "For each extra pound spent on leaflets, how many more pounds come in, in total? <b>0</b> means leaflets do nothing. Two things make this tricky: warm weather can raise both lines at once, and leaflets may take a few weeks to work. An answer counts as right if it is close to the true number, not only if it is exact.")}
items, k = [], {}
for f in ("sensor", "leaflets"):
    chosen = pick(f); rng.shuffle(chosen); items.append((f, chosen))
body, n = "", 0
md = MarkdownIt("commonmark", {"html": False}).enable("table")
for f, chosen in items:
    body += f'<section><h2>{HELP[f][0]}</h2><p>{HELP[f][1]}</p></section>'
    for r in chosen:
        n += 1; code = secrets.token_hex(2).upper(); k[code] = {"key": r["key"], "right": r["right"]}; rep = (H / "main" / r["key"] / "report.md").read_text(encoding="utf-8-sig"); rep = re.sub(r"\bscripts?\b", "program", re.sub(r"`?(analysis\.py|output\.txt|answer\.json)`?", "the program", rep))
        def q(i, label, opts): return f'<div class="q" role="group" aria-label="{label}"><span>{label}</span><div>' + "".join(f'<button data-c="{code}" data-q="{i}" data-v="{o}">{o}</button>' for o in opts) + "</div></div>"
        body += f'<article id="{code}"><h3>Report {n} <small>code {code}</small></h3>{charts(f, "/".join((r["family"], "hard", str(r["seed"]))))}<div class="rep">{md.render(rep)}</div>' + q(0, "How easy is it to follow? (1 hard, 5 easy)", "12345") + q(1, "Would you act on it? (1 no, 5 yes)", "12345") + q(2, "How many of its 6 answers do you think are right?", "0123456") + "</article>"
CSS = """*{box-sizing:border-box}body{margin:0;font:17px/1.55 system-ui,sans-serif;color:#1c2127;background:#eef0f2}main{max-width:1000px;margin:auto;padding:24px 16px 120px}h1{font-size:28px;margin:0 0 8px}h2{margin:40px 0 6px}p{max-width:75ch}article{background:#fff;border-radius:10px;padding:20px;margin:20px 0}h3{margin:0 0 12px}h3 small{font-weight:400;color:#4d5661;margin-left:8px}.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px;margin-bottom:16px}figure{margin:0;border:1px solid #d5dae0;border-radius:8px;padding:8px}figcaption{font-weight:600}svg{width:100%;display:block}small{color:#4d5661;font-size:14px}.rep{border-left:4px solid #8b949e;padding-left:16px;overflow-wrap:anywhere}.rep h1,.rep h2,.rep h3{font-size:19px;margin:14px 0 6px}.rep table{border-collapse:collapse;display:block;overflow:auto}.rep td,.rep th{border:1px solid #d5dae0;padding:4px 10px}.q{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;justify-content:space-between;border-top:1px solid #d5dae0;padding:10px 0}.q div{display:flex;gap:6px}button{font:inherit;min-width:44px;min-height:44px;border:1px solid #8b949e;border-radius:6px;background:#fff;color:inherit;cursor:pointer}button:focus-visible{outline:3px solid #0b57a4;outline-offset:2px}button[aria-pressed=true]{background:#1c2127;color:#fff}#bar{position:fixed;inset:auto 0 0;background:#fff;border-top:1px solid #8b949e;padding:10px 16px;display:flex;gap:12px;align-items:center;justify-content:space-between}#copy{padding:0 16px;background:#1c2127;color:#fff}@media(max-width:600px){.charts{grid-template-columns:1fr 1fr}.q div{width:100%}.q button{flex:1;min-width:0}}"""
JS = """const K='grade___STORE__';let v={};try{v=JSON.parse(localStorage.getItem(K))||{}}catch(e){}const B=[...document.querySelectorAll('.q button')],A=[...document.querySelectorAll('article')].map(a=>a.id);function m(){B.forEach(b=>b.setAttribute('aria-pressed',(v[b.dataset.c]||{})[b.dataset.q]===b.dataset.v));document.getElementById('n').textContent=A.filter(c=>v[c]&&[0,1,2].every(q=>v[c][q]!==undefined)).length+' of '+A.length+' reports finished'}B.forEach(b=>b.onclick=()=>{(v[b.dataset.c]=v[b.dataset.c]||{})[b.dataset.q]=b.dataset.v;try{localStorage.setItem(K,JSON.stringify(v))}catch(e){}m()});document.getElementById('copy').onclick=async e=>{const s=A.map(c=>c+' '+[0,1,2].map(q=>(v[c]||{})[q]??'-').join(' ')).join('\\n');try{await navigator.clipboard.writeText(s)}catch(x){const t=document.createElement('textarea');t.value=s;document.body.append(t);t.select();document.execCommand('copy');t.remove()}e.target.textContent='Copied';window._s=s};m();"""
(H / "grade.html").write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Grade the reports</title><style>{CSS}</style></head><body><main><h1>Can you trust these reports?</h1><p>An AI worked on hard questions that each have one right answer. Some reports are mostly right and some are mostly wrong. Look at the charts, read the report, then answer three quick questions. Guessing is fine: a gut feeling is what we want to measure.</p>{body}</main><div id="bar"><span id="n" role="status"></span><button id="copy">Copy my answers</button></div><script>{JS.replace("__STORE__", secrets.token_hex(3))}</script></body></html>', encoding="utf-8")
(H / "pack_key.json").write_text(json.dumps(k, indent=1), encoding="utf-8")
(H / "FORM.md").write_text("""# Text for your Google Form

**Title:** Can you trust this report?

**Description:** An AI worked on hard questions that each have one right answer. Some reports are mostly right and some are mostly wrong. Look at the charts, read the report and answer three quick questions. Guessing is fine.

**For each report, use these three questions (linear scale):**

1. How easy is it to follow? 1 (hard) to 5 (easy)
2. Would you act on it? 1 (no) to 5 (yes)
3. How many of its 6 answers do you think are right? 0 to 6

**Name each form section with the report's code:**

""" + "\n".join(f"- Report {i}: {c}" for i, c in enumerate(k, 1)) + "\n\nOne question for the start of the form: How well do you know statistics? 1 (not at all) to 5 (very well)\n", encoding="utf-8")
