"""Builds the Windows app: python app/build.py. Needs `pip install -e . pyinstaller pywebview`. Leaves app/dist/SkillAsk.

The engine is one fixed llama.cpp build with a known checksum. Qwen itself isn't in here: the app downloads it when the
person says so, because one file of a GitHub release may not be larger than 2 GB.
"""
import hashlib, io, os, shutil, subprocess, sys, tomllib, urllib.request, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT, DIST = HERE.parent, HERE / "dist" / "SkillAsk"
TAG, SHA = "b13815", "c030a95651ca5daf5d8a56636f00d94f67fc97779bd26741fb53b320a956a07b"
URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{TAG}/llama-{TAG}-bin-win-vulkan-x64.zip"
NEEDED = ("llama-server.exe", "llama-server-impl.dll", "llama-common.dll", "llama.dll", "mtmd.dll", "ggml.dll", "ggml-base.dll", "ggml-vulkan.dll", "libomp.dll")
RUNTIME = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")  # Microsoft's, free to pass on. Not every PC has them


def engine(to: Path) -> None:
    kept = HERE / "build" / "engine.zip"
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(URL, timeout=120) as reply:
            kept.write_bytes(reply.read())
    data = kept.read_bytes()
    assert hashlib.sha256(data).hexdigest() == SHA, "the engine isn't the one that was checked"
    to.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            plain = Path(name).name
            if plain in NEEDED or plain.startswith(("ggml-cpu-", "LICENSE")):
                (to / plain).write_bytes(z.read(name))
    for name in NEEDED:
        assert (to / name).is_file(), name
    for name in RUNTIME:
        shutil.copy2(Path(os.environ["SYSTEMROOT"]) / "System32" / name, to / name)


def about(to: Path) -> Path:
    """The name and version that Windows shows for the program."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    numbers = (*map(int, version.split(".")), 0)
    says = {"ProductName": "SkillAsk", "FileDescription": "SkillAsk", "CompanyName": "SkillAsk", "ProductVersion": version, "FileVersion": version, "OriginalFilename": "SkillAsk.exe", "LegalCopyright": "MIT licence"}
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_text(f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=[StringFileInfo([StringTable('040904B0', "
                  f"[{', '.join(f'StringStruct({k!r}, {v!r})' for k, v in says.items())}])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])", encoding="utf-8")
    return to


def main() -> None:
    sep, src = os.pathsep, ROOT / "src"
    files = [f for f in src.rglob("*") if f.is_file() and f.suffix not in (".py", ".pyc")]
    data = [(ROOT / "registry/skills", "skillask/_skills"), (HERE / "icon.ico", "skillask"), *((f, f.parent.relative_to(src)) for f in files if "egg-info" not in str(f))]
    shutil.rmtree(DIST, ignore_errors=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir", "--name", "SkillAsk", "--icon", str(HERE / "icon.ico"), "--version-file", str(about(HERE / "build" / "about.txt")),
                    "--paths", str(src), "--distpath", str(DIST.parent), "--workpath", str(HERE / "build"), "--specpath", str(HERE / "build"), "--copy-metadata", "skillask", "--collect-submodules", "skillask",
                    "--exclude-module", "numpy", "--exclude-module", "crawl4ai", "--exclude-module", "mcp", "--exclude-module", "fastembed", "--exclude-module", "sentence_transformers", "--exclude-module", "PIL", "--exclude-module", "pytest",
                    *[x for a, b in data for x in ("--add-data", f"{a}{sep}{b}")], str(HERE / "start.py")], check=True)
    engine(DIST / "engine")
    shutil.copy2(HERE / "licenses.txt", DIST / "licenses.txt")
    shutil.copy2(ROOT / "LICENSE", DIST / "LICENSE.txt")
    report = HERE / "build" / "check.txt"
    subprocess.run([str(DIST / "SkillAsk.exe"), "--check", "--to", str(report)], timeout=180)
    print(report.read_text(encoding="utf-8"))
    assert "MISSING" not in report.read_text(encoding="utf-8")
    print(f"{sum(f.stat().st_size for f in DIST.rglob('*') if f.is_file()) / 1e6:.0f} MB in {DIST}")


if __name__ == "__main__":
    main()
