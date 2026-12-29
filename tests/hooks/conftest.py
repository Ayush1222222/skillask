"""A throw-away SKILLGATE_HOME with the real hook code and a stub router."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

STUB_ROUTER = '''
import os, sys, time
from types import SimpleNamespace as NS

RULES = [
    {"id": "no-foo", "type": "regex", "pattern": "foo", "files": ["*.txt"], "message": "Remove foo.", "severity": "error"},
    {"id": "no-bar", "type": "regex", "pattern": "bar", "files": ["*.txt"], "message": "Avoid bar.", "severity": "warning"},
    {"id": "slow", "type": "regex", "pattern": "(a+)+$", "files": ["*.slow"], "message": "x", "severity": "error"},
]

def route(prompt, cwd, *, session_id=None, prompt_id=None, registry_dir=None, config=None):
    print("stray library output")
    if "crash" in prompt:
        raise RuntimeError("router crashed")
    if "exit2" in prompt:
        sys.exit(2)
    if "hang" in prompt:
        time.sleep(60)
    selected = [] if "nothing" in prompt else ["demo", "second"]
    return NS(selected_skills=selected, confidence=0.9, reason="stub", candidates=[{"id": "demo", "score": 0.9}],
              latency_ms=1.0, decided_by="deterministic", injected_tokens=1, tokens_saved=1, workspace_signals={})

def load_skill(skill_id, registry_dir=None):
    body = "Demo b\\u00f6dy \\u2713\\n" + "line of text\\n" * int(os.environ.get("STUB_LINES", "1"))
    path = os.path.join(os.environ["SKILLGATE_HOME"], "registry", "skills", skill_id + ".md")
    return NS(id=skill_id, name="Demo Skill", description="Demo work.", path=path, body=body, verification_rules=RULES)
'''


class Home:
    def __init__(self, root: Path):
        self.root = root
        self.project = root.parent / "project"
        self.project.mkdir()
        shutil.copytree(REPO / ".claude/hooks", root / ".claude/hooks", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(REPO / "src/skillgate", root / "src/skillgate", ignore=shutil.ignore_patterns("__pycache__"))
        (root / "src/router").mkdir()
        (root / "src/router/__init__.py").write_text(STUB_ROUTER, encoding="utf-8")
        (root / "registry/skills").mkdir(parents=True)
        (root / "registry/skills/demo.md").write_text("demo", encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("SKILLGATE_")}
        self.env["SKILLGATE_HOME"] = str(root)

    def raw(self, script, payload: bytes, args=(), **env):
        return subprocess.run(
            [sys.executable, "-I", str(self.root / ".claude/hooks" / f"{script}.py"), *args],
            input=payload, capture_output=True, timeout=60, cwd=self.project, env={**self.env, **env},
        )

    def payload(self, **fields) -> bytes:
        base = {"session_id": "s1", "prompt_id": "p1", "cwd": str(self.project)}
        return json.dumps({**base, **fields}, ensure_ascii=False).encode("utf-8")

    def prompt(self, text="do it", env=None, args=(), **fields):
        data = self.payload(hook_event_name="UserPromptSubmit", prompt=text, **fields)
        return self.raw("route_skill", data, args=args, **(env or {}))

    def edited(self, path, tool="Write", before=None, response=None, **fields):
        """``before`` is the original content; None means the tool created the file."""
        tool_input = {"file_path": str(path), **({"old_string": "" if before is None else "x"} if tool == "Edit" else {})}
        if response is None:  # the shape Claude Code 2.1.353 sends
            response = {"filePath": str(path), "originalFile": before}
            if tool == "Write":
                response["type"] = "create" if before is None else "update"
        data = self.payload(hook_event_name="PostToolUse", tool_name=tool, tool_input=tool_input, tool_response=response, **fields)
        return self.raw("audit_output", data)

    def stop(self, **fields):
        return self.raw("enforce_gate", self.payload(hook_event_name="Stop", stop_hook_active=False, **fields))

    def write(self, name, text) -> Path:
        path = self.project / name
        path.write_bytes(text.encode("utf-8"))
        return path

    def state(self, session="s1"):
        return json.loads((self.root / ".skillgate/state" / f"{session}.json").read_text(encoding="utf-8"))

    def errors(self) -> str:
        path = self.root / "logs/hook_errors.log"
        return path.read_text(encoding="utf-8") if path.exists() else ""


    def with_real_router(self):
        """Swap the stub for copies of the real router and registry."""
        for part in ("src/router", "registry/skills"):
            shutil.rmtree(self.root / part)
            shutil.copytree(REPO / part, self.root / part, ignore=shutil.ignore_patterns("__pycache__"))
        return self


@pytest.fixture
def home(tmp_path):
    root = tmp_path / "home dir"  # a space, as in many Windows user names
    root.mkdir()
    return Home(root)
