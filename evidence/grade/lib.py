"""Shared pieces of the grader. A check is (question, name, words it comes from, True/False/None, note); question is works, holds or shown."""
import json, os, re, subprocess, sys, tempfile, shutil
from contextlib import contextmanager
from pathlib import Path
H = Path(__file__).parent; PY = H / ".venv" / "Scripts" / "python.exe"; NODE = shutil.which("node")
def clean_env(**more): return {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT") if k in os.environ} | {"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"} | more
@contextmanager
def folder(files):
    d = Path(tempfile.mkdtemp(prefix="grade-"))
    try:
        ws = d / "ws"; ws.mkdir()
        for f, t in files.items():
            p = (ws / f).resolve(); assert ws.resolve() in p.parents, "path outside the folder"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8", newline="\n")
        yield ws
    finally: shutil.rmtree(d, ignore_errors=True)
def run(cmd, cwd, env=None, timeout=40, stdin=""):
    tmp = str(Path(cwd).parent)
    try: p = subprocess.run([str(c) for c in cmd], cwd=cwd, env=clean_env(TEMP=tmp, TMP=tmp, PATH=os.path.dirname(NODE)) | (env or {}), input=stdin.encode(), capture_output=True, timeout=timeout); return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired: return None, "", "timeout"
def harness(name, files, *args, env=None, timeout=40):
    """Run a harness beside the finished work and read the one JSON line it prints. None if it could not judge."""
    with folder(files) as ws:
        cmd = [NODE, H / "harness" / name] if name.endswith(".cjs") else [PY, H / "harness" / name]; code, out, err = run([*cmd, *args], ws, env, timeout)
        got = [l for l in out.splitlines() if l.startswith("@@")]
        return (json.loads(got[-1][2:]) if got else None), (err or out)[-400:]
