"""Puts the engine for the website's skill finder in a folder: python engine.py <site folder>

The page then runs SkillAsk's own code in the browser, with Pyodide (Python for browsers). It is built when the site is
published and isn't kept in the repo, because every install of SkillAsk downloads the whole repo.
"""
import hashlib, json, shutil, sys, urllib.request, zipfile
from pathlib import Path
B = Path(__file__).resolve().parent
ROOT = B.parent.parent
PY = B / "node_modules/pyodide"
FILES = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")


def app(out: Path) -> None:
    """Our code and skills. The same input gives the same file."""
    files = [(f, f"{d}/{f.name}") for d in ("router", "skillask") for f in (ROOT / "src" / d).iterdir() if f.suffix in (".py", ".json", ".md")]
    files += [(f, f"skillask/_skills/{f.name}") for f in (ROOT / "registry/skills").glob("*.md")]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f, name in sorted(files, key=lambda x: x[1]):
            z.writestr(zipfile.ZipInfo(name), f.read_bytes().replace(b"\r\n", b"\n"), zipfile.ZIP_DEFLATED)


def yaml(out: Path) -> str:
    """PyYAML for this engine, from Pyodide's own download address, checked against the list that came with it."""
    lock = json.loads((PY / "pyodide-lock.json").read_text(encoding="utf-8"))["packages"]["pyyaml"]
    version = json.loads((PY / "package.json").read_text(encoding="utf-8"))["version"]
    kept = PY / lock["file_name"]
    if not kept.exists():
        with urllib.request.urlopen(f"https://cdn.jsdelivr.net/pyodide/v{version}/full/{lock['file_name']}", timeout=60) as page:
            data = page.read()
        if hashlib.sha256(data).hexdigest() != lock["sha256"]:
            raise SystemExit("PyYAML is not the file that Pyodide lists")
        kept.write_bytes(data)
    shutil.copy(kept, out / lock["file_name"])
    return lock["file_name"]


def main(site: Path) -> None:
    new = site / "engine" / "new"
    new.mkdir(parents=True)
    for name in FILES: shutil.copy(PY / name, new / name)
    shutil.copy(B / "finder.js", new / "finder.js")
    app(new / "app.zip")
    (new / "parts.json").write_text(json.dumps({"yaml": yaml(new)}), encoding="utf-8")
    # A new address when anything changed, so that no browser mixes old and new parts, and none loads the same parts twice.
    name = hashlib.sha256(b"".join(hashlib.sha256(f.read_bytes()).digest() for f in sorted(new.iterdir()))).hexdigest()[:12]
    new.rename(new.with_name(name))
    size = sum(f.stat().st_size for f in new.with_name(name).iterdir())
    (site / "engine.json").write_text(json.dumps({"worker": f"engine/{name}/finder.js"}), encoding="utf-8")
    print(f"engine/{name}: {size / 1e6:.1f} MB before compression")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
