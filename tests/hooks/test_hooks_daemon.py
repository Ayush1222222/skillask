"""``skillgate daemon`` with the real router: parity and fallbacks."""

import json
import subprocess
import sys

import pytest
from daemon_fixtures import Server

ROUTE = "route('review the sql query', {cwd!r})"


@pytest.fixture
def server(home):
    value = Server(home)
    yield value
    value.close()


def ask_route(server, **env):
    return server.ask(ROUTE.format(cwd=str(server.home.project)), **env)


def test_parity_with_in_process_routing(server):
    """Prompts come from the registry's own triggers, plus edge cases."""
    project = server.home.project
    (project / "package.json").write_text('{"dependencies": {"react": "18"}}', encoding="utf-8")
    (project / "app.py").write_text("import fastapi", encoding="utf-8")
    server.start()
    code = """
import json, os, sys
sys.path.insert(0, sys.argv[1])
from router import load_registry, load_skill, route
from skillgate import daemon_client
prompts = ["", "   ", "asdf qwer zxcv", "what is 2 + 2", "\\u4f60\\u597d \\u2713 \\ud800", "x" * 100000]
for skill in load_registry():
    prompts += skill.triggers_positive[:2] + skill.triggers_negative[:1] + ["use " + skill.id]
fields = ("selected_skills", "candidates", "confidence", "reason", "decided_by", "injected_tokens", "tokens_saved", "workspace_signals")
bad, picked = [], 0
for prompt in prompts:
    here, reply = route(prompt, sys.argv[2]), daemon_client.route(prompt, sys.argv[2])
    if reply is None or any(getattr(here, f) != reply["result"][f] for f in fields):
        bad.append(prompt[:80])
    elif here.selected_skills:
        skill = load_skill(here.selected_skills[0]); picked += 1
        if reply["skill"] != {"id": skill.id, "name": skill.name, "body": skill.body}:
            bad.append(prompt[:80])
    elif reply["skill"] is not None:
        bad.append(prompt[:80])
print(json.dumps([len(prompts), picked, bad]))
"""
    done = subprocess.run([sys.executable, "-I", "-c", code, str(server.home.root / "src"), str(project)],
                          capture_output=True, text=True, env=server.home.env, cwd=project, timeout=110)
    assert done.returncode == 0, done.stderr
    total, picked, bad = json.loads(done.stdout)
    assert bad == [] and total > 100 and picked > 30


def test_hook_uses_the_daemon_without_importing_the_router(server):
    home = server.home
    direct = home.prompt("tune a slow sql query")
    server.start()
    before = server.routes()
    script = str(home.root / ".claude/hooks/route_skill.py")
    done = subprocess.run([sys.executable, "-I", "-X", "importtime", script], capture_output=True, env=home.env,
                          input=home.payload(prompt="tune a slow sql query"), timeout=60)
    assert done.stdout == direct.stdout
    imported = {line.rsplit(b"|", 1)[-1].strip().split(b".")[0] for line in done.stderr.splitlines() if b"|" in line}
    assert b"skillgate" in imported and not imported & {b"router", b"sqlite3", b"yaml"}
    assert server.status()["served"] == 1 and server.routes() == before + 1
    last = json.loads((home.root / "logs/routes.jsonl").read_text("utf-8").splitlines()[-1])
    assert (last["session_id"], last["prompt_id"]) == ("s1", "p1")


def test_different_settings_fall_back(server, tmp_path):
    server.start()
    assert ask_route(server)["ok"]
    assert ask_route(server, SKILLGATE_THRESHOLD="0.42")["ok"]  # the same value, spelled out
    for name, value in {
        "SKILLGATE_REGISTRY": str(tmp_path), "SKILLGATE_LOG_DIR": str(tmp_path / "l"), "SKILLGATE_CACHE_DIR": str(tmp_path / "c"),
        "SKILLGATE_THRESHOLD": "0.9", "SKILLGATE_RERANKER": "gemini", "SKILLGATE_EMBEDDINGS": "openai",
        "SKILLGATE_LOG_PROMPTS": "1",
    }.items():
        assert ask_route(server, **{name: value}) is None, name
    other = tmp_path / "elsewhere/logs"
    assert server.home.prompt("tune a slow sql query", env={"SKILLGATE_LOG_DIR": str(other)}).returncode == 0
    assert (other / "routes.jsonl").exists()  # the hook did it in-process, with the caller's settings
    (server.home.root / ".env").write_text("SKILLGATE_THRESHOLD=0.8\n", encoding="utf-8")
    assert ask_route(server) is None
    assert server.ask("route('x', 'relative')") is None
    assert ask_route(server, SKILLGATE_LOG_DIR="relative") is None


def test_keys_are_never_sent(server):
    keys = {"ANTHROPIC_API_KEY": "sk-secret-1", "GEMINI_API_KEY": "sk-secret-2", "OPENAI_API_KEY": "sk-secret-3"}
    sent = server.ask("caller_settings()", SKILLGATE_THRESHOLD="0.5", **keys)
    assert sent["SKILLGATE_THRESHOLD"] == "0.5" and "sk-secret" not in json.dumps(sent)
    server.start(**keys)
    assert ask_route(server)["ok"]
    refused = server.cli("daemon", SKILLGATE_RERANKER="gemini")
    assert refused.returncode == 1 and "offline" in refused.stderr


def test_registry_changes_are_seen_at_once(server):
    server.start()
    call = f"route('use brand-new-thing', {str(server.home.project)!r})"
    assert server.ask(call)["result"]["selected_skills"] == []
    path = server.home.root / "registry/skills/brand-new-thing.md"
    text = "---\nid: brand-new-thing\nname: New\ndescription: d\ntriggers_positive: [zebra stripes]\n---\nbody {}\n"
    for version in ("one", "version two"):
        path.write_text(text.format(version), encoding="utf-8")
        assert server.ask(call)["skill"] == {"id": "brand-new-thing", "name": "New", "body": f"body {version}"}
    path.unlink()
    assert server.ask(call)["result"]["selected_skills"] == []
