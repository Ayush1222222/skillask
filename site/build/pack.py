"""Makes ../skillask-website.html, the whole site in one file. Run after every change: python pack.py"""
import base64, re
from pathlib import Path
S = Path(__file__).resolve().parent.parent
b = lambda f: base64.b64encode((S / f).read_bytes()).decode()
r = lambda f: (S / f).read_text(encoding="utf-8")
css = re.sub(r"url\((fonts/[^)]+)\)", lambda m: f"url(data:font/woff2;base64,{b(m[1])})", r("style.css"))
t = r("index.html").replace('<link rel="stylesheet" href="style.css">', f"<style>{css}</style>")
t = t.replace('href="gains/', 'href="' + re.search(r'rel="canonical" href="([^"]+)', t)[1] + "gains/")  # one file has no gains page next to it
t = re.sub(r'src="(app/[^"]+\.webp)"', lambda m: f'src="data:image/webp;base64,{b(m[1])}"', t)
t = t.replace('<script src="app.js"></script>', "<script>" + r("app.js").replace("</script", "<\\/script") + "</script>")
(S / "skillask-website.html").write_text(t.replace("logo.svg", "data:image/svg+xml;base64," + b("logo.svg")), encoding="utf-8", newline="\n")
