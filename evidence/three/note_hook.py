"""Sends the checking sentence the way SkillGate's prompt hook does."""
import json, sys
sys.path.insert(0, "<local>/three")
from steps import METHOD_NOTE, gives_method_steps
if gives_method_steps(json.loads(sys.stdin.buffer.read()).get("prompt", "")): print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": METHOD_NOTE}}))
