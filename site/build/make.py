"""Builds the page: fills in the logos, the numbers and the install steps, bundles the code, packs one file. Run: python make.py"""
import html, json, re, subprocess, sys
from pathlib import Path
B = Path(__file__).resolve().parent
ROOT = B.parent.parent
SETUP = "https://github.com/Ayush1222222/skillask/releases/latest/download/SkillAsk-Setup.exe"


def install() -> dict[str, str]:
    """The install steps, straight from the README."""
    t = (ROOT / "README.md").read_text(encoding="utf-8")
    find = lambda p: re.search(p, t, re.S | re.M)[1].strip()
    add = find(r"^(claude mcp add [^\n]+)")
    server = add.split(" -- ", 1)[1]
    return {"first": find(r"^(uvx --from [^\n]+)"), "json": find(r"```json\n(.*?mcpServers.*?)```"), "cursor": find(r"\((https://cursor\.com/[^)]+)\)"),
            "claude_add": add, "codex_add": "codex mcp add skillask -- " + server, "agy_add": "agy mcp add skillask -- " + server}


def skills() -> int:
    """How many skills the app looks through: the library and our own, without the ones that only fill a gap."""
    sys.path.insert(0, str(ROOT / "src"))
    from skillask import library

    return len(library.every())


def gains() -> dict[str, str]:
    """The numbers for the skill gains part, straight from that page's data."""
    d = json.loads((ROOT / "skill-gains/data.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    row = lambda k: (f'    <li><a href="gains/#{k["kind"].replace(" ", "%20")}"><span class="name">{k["kind"]}</span><span class="track" aria-hidden="true">'
                     f'<i class="base" style="width:{k["wo"] / .72:.1f}%"></i><i class="add" style="width:{(k["w"] - k["wo"]) / .72:.1f}%"></i></span>'
                     f'<strong>+{k["w"] - k["wo"]:.0f}</strong></a></li>')
    return {"wo": f"{d['total']['wo']:.0f}%", "w": f"{d['total']['w']:.0f}%", "jobs": str(d["total"]["n"]), "setups": str(len(d["setups"])), "runs": f"{d['trials']:,}",
            "kinds": "\n".join(row(k) for k in sorted(d["kinds"], key=lambda k: k["wo"] - k["w"]))}


def main() -> None:
    t = (B / "page.html").read_text(encoding="utf-8")
    parts = json.loads((B / "logos.json").read_text()) | gains() | {"setup": SETUP, "skills": str(skills())} | {k: html.escape(v) for k, v in install().items()}
    for k, v in parts.items(): t = t.replace("{{" + k + "}}", v)
    assert "{{" not in t
    (B.parent / "index.html").write_text(t, encoding="utf-8", newline="\n")
    subprocess.run(["node", "node_modules/esbuild/bin/esbuild", "main.js", "--bundle", "--minify", "--format=iife", "--outfile=../app.js", "--log-level=warning"], cwd=B, check=True)
    subprocess.run([sys.executable, "pack.py"], cwd=B, check=True)


if __name__ == "__main__":
    main()
