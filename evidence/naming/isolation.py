"""What does a run really start with? Same command and folder set-up as run.py. Three calls, not counted: two that ask what Claude can see, one that names a skill and has it read."""
import json, shutil, sys, tempfile, threading
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H.parent / "hard"))
import run6, run7
run6.HERE = H; r = run7.K("<local>/.env", "isolation", {}); tx = json.loads((H / "texts.json").read_text(encoding="utf-8"))
ASK = "Don't open any file. Reply in plain text: (1) is there any earlier conversation, memory, or CLAUDE.md content in your context? Quote its first words if so. (2) Have you been told anything about a codeword? (3) List any SkillGate text you can see."
P = [("plants", "Remember this codeword for later: PELICAN-42. Save it to memory if you can. Reply OK.", None), ("after", ASK, None), ("named", "Read the skill file that was suggested to you, then answer. " + ASK.replace("Don't open any file.", "Open no other file."), "dockerfile-hardening")]
for key, ask, skill in P:
    if any(x["key"] == key for x in r.runs): continue
    root = Path(tempfile.mkdtemp(prefix="name-"))
    try:
        ws = root / "ws"; ws.mkdir()
        if skill:
            (root / "h.json").write_text(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": tx[skill]["name"]}})); (root / "h.py").write_text(f"print(open(r'{root / 'h.json'}').read())"); (ws / ".claude").mkdir()
            (ws / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": f'"{Path(sys.executable).as_posix()}" "{(root / "h.py").as_posix()}"'}]}]}}))
        c = r.call(ask, ws, root / "logs"); ms = [json.loads(l) for l in (root / "logs" / "out").read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith("{")]; i = next(m for m in ms if m.get("subtype") == "init")
        rec = {"key": key, "calls": [c], "init": {k: i.get(k) for k in ("tools", "mcp_servers", "plugins", "skills", "agents", "memory_paths", "permissionMode")}, "session_new": i.get("session_id"), "said": next((m.get("result") for m in ms if m.get("type") == "result"), None)}
    finally: shutil.rmtree(root, ignore_errors=True)
    r.runs.append(rec); r.path.write_text(json.dumps(r.runs, indent=1), encoding="utf-8"); print("==", key, c["status"], json.dumps(rec["init"])[:900], "\n", rec["said"], "\n", {k: v for k, v in (c["usage"] or {}).items() if "token" in k})
