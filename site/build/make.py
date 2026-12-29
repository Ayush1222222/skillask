"""Builds the page: fills in the logos, bundles the code, packs one file. Run: python make.py"""
import json, subprocess, sys
from pathlib import Path
B = Path(__file__).resolve().parent
t = (B / "page.html").read_text(encoding="utf-8")
for k, v in json.loads((B / "logos.json").read_text()).items(): t = t.replace("{{" + k + "}}", v)
assert "{{" not in t
(B.parent / "index.html").write_text(t, encoding="utf-8", newline="\n")
subprocess.run(["node", "node_modules/esbuild/bin/esbuild", "main.js", "--bundle", "--minify", "--format=iife", "--outfile=../app.js", "--log-level=warning"], cwd=B, check=True)
subprocess.run([sys.executable, "pack.py"], cwd=B, check=True)
