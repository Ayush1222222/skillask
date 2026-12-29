import json
import subprocess
import sys

import pytest

from skillgate import cli, installer, paths


@pytest.fixture
def ready(home, monkeypatch):
    """In-process installer pointed at the temporary home and an isolated user folder."""
    for name in list(__import__("os").environ):
        if name.startswith("SKILLGATE_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SKILLGATE_HOME", str(home.root))
    user = home.root.parent / "user"
    user.mkdir()
    monkeypatch.setattr(installer.Path, "home", classmethod(lambda cls: user))
    home.settings = home.project / ".claude/settings.json"
    return home


def run(*args):
    return cli.main([*args])


def put(home, value):
    home.settings.parent.mkdir(exist_ok=True)
    home.settings.write_bytes(value if isinstance(value, bytes) else json.dumps(value, indent=4).encode())


USER = {
    "model": "opus",
    "permissions": {"allow": ["Bash(ls)"]},
    "hooks": {
        "Stop": [{"hooks": [{"type": "command", "command": "mine.sh"}]}],
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "x", "args": ["route_skill.py"]}]}],
    },
}


def test_install_status_uninstall_round_trip(ready, capsys):
    assert run("status", "--project", str(ready.project)) == 1
    assert run("install", "--project", str(ready.project)) == 0
    settings = json.loads(ready.settings.read_text("utf-8"))
    assert set(settings["hooks"]) == {"UserPromptSubmit", "PostToolUse", "Stop"}
    assert settings["hooks"]["PostToolUse"][0]["matcher"] == "Edit|Write"
    assert run("status", "--project", str(ready.project)) == 0
    before = ready.settings.read_bytes()
    assert run("install", "--project", str(ready.project)) == 0
    assert "already installed" in capsys.readouterr().out
    assert ready.settings.read_bytes() == before
    assert run("uninstall", "--project", str(ready.project)) == 0
    assert not ready.settings.exists()
    assert run("uninstall", "--project", str(ready.project)) == 0


def test_other_settings_survive(ready):
    put(ready, USER)
    original = ready.settings.read_bytes()
    installer.install(ready.project)
    settings = json.loads(ready.settings.read_text("utf-8"))
    assert settings["hooks"]["Stop"][0] == USER["hooks"]["Stop"][0] and len(settings["hooks"]["Stop"]) == 2
    assert list(settings) == list(USER)
    backups = list(ready.settings.parent.glob("*backup*"))
    assert len(backups) == 1 and backups[0].read_bytes() == original
    installer.uninstall(ready.project)
    assert json.loads(ready.settings.read_text("utf-8")) == USER


def test_entry_moved_into_a_user_group(ready):
    installer.install(ready.project)
    settings = json.loads(ready.settings.read_text("utf-8"))
    settings["hooks"]["Stop"][0]["hooks"].append({"type": "command", "command": "mine.sh"})
    put(ready, settings)
    installer.uninstall(ready.project)
    left = json.loads(ready.settings.read_text("utf-8"))
    assert left == {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine.sh"}]}]}}


def test_format_is_preserved(ready):
    put(ready, '\ufeff{\r\n\t"name": "ünï"\r\n}\r\n'.encode("utf-8"))
    installer.install(ready.project)
    text = ready.settings.read_bytes().decode("utf-8")
    assert '\r\n\t"name": "ünï"' in text and "\n" not in text.replace("\r\n", "")


@pytest.mark.parametrize("content", [b"{broken", b"[]", b'{"hooks": []}', b'{"hooks": {"Stop": {}}}', b"\xff\xfe{"])
def test_unexpected_settings_are_not_touched(ready, content, capsys):
    put(ready, content)
    assert run("install", "--project", str(ready.project)) == 1
    assert run("uninstall", "--project", str(ready.project)) == 1
    assert run("status", "--project", str(ready.project)) == 1
    assert ready.settings.read_bytes() == content
    assert [p.name for p in ready.settings.parent.iterdir()] == ["settings.json"]


def test_status_and_install_detect_breakage(ready, capsys):
    installer.install(ready.project)
    project = str(ready.project)
    script = ready.root / ".claude/hooks/enforce_gate.py"
    saved = script.read_bytes()
    script.unlink()
    assert run("status", "--project", project) == 1
    assert "enforce_gate.py" in capsys.readouterr().out
    assert run("install", "--project", project) == 1
    script.write_bytes(saved)

    skill = ready.root / "registry/skills/demo.md"
    skill.unlink()
    assert run("status", "--project", project) == 1
    assert "no skills" in capsys.readouterr().out
    skill.write_text("demo", encoding="utf-8")

    router = ready.root / "src/router/__init__.py"
    saved = router.read_bytes()
    router.write_text("import not_a_module", encoding="utf-8")
    assert run("status", "--project", project) == 1
    assert "not_a_module" in capsys.readouterr().out
    router.write_bytes(saved)

    local = ready.settings.with_name("settings.local.json")
    local.write_text('{"disableAllHooks": true}', encoding="utf-8")
    assert run("status", "--project", project) == 1
    local.unlink()

    settings = json.loads(ready.settings.read_text("utf-8"))
    del settings["hooks"]["Stop"]
    settings["hooks"]["PostToolUse"][0]["hooks"][0]["command"] = "C:/gone/python.exe"
    put(ready, settings)
    assert run("status", "--project", project) == 1
    out = capsys.readouterr().out
    assert "expected 1" in out and "gone" in out
    assert run("install", "--project", project) == 0
    assert run("status", "--project", project) == 0


def installed(ready, event, payload):
    entry = json.loads(ready.settings.read_text("utf-8"))["hooks"][event][-1]["hooks"][0]
    return subprocess.run([entry["command"], *entry["args"]], input=payload, capture_output=True,
                          cwd=ready.project, env=ready.env, timeout=30)


def test_installed_commands_run_the_whole_loop(ready):
    installer.install(ready.project)
    # Modules in the user's project must not shadow ours.
    for name in ("json.py", "router.py", "yaml.py"):
        ready.write(name, "raise SystemExit(2)")
    assert b"additionalContext" in installed(ready, "UserPromptSubmit", ready.payload(prompt="x")).stdout
    path = ready.write("a.txt", "foo")
    edit = ready.payload(tool_name="Write", tool_input={"file_path": str(path)},
                         tool_response={"type": "create", "originalFile": None})
    assert json.loads(installed(ready, "PostToolUse", edit).stdout)["decision"] == "block"
    assert installed(ready, "Stop", ready.payload()).returncode == 2



def test_router_only_and_back(ready, capsys):
    put(ready, USER)
    project = str(ready.project)
    assert run("install", "--project", project, "--router-only") == 0
    settings = json.loads(ready.settings.read_text("utf-8"))
    assert settings["hooks"]["Stop"] == USER["hooks"]["Stop"] and "PostToolUse" not in settings["hooks"]
    assert settings["hooks"]["UserPromptSubmit"][0]["hooks"][0]["args"][-1] == "--router-only"
    capsys.readouterr()
    assert run("status", "--project", project) == 0
    out = capsys.readouterr().out
    assert "router only" in out and "Installed: UserPromptSubmit\n" in out and "Daemon:   not running" in out
    before = ready.settings.read_bytes()
    assert run("install", "--project", project, "--router-only") == 0
    assert ready.settings.read_bytes() == before

    context = json.loads(installed(ready, "UserPromptSubmit", ready.payload(prompt="x")).stdout)
    context = context["hookSpecificOutput"]["additionalContext"]
    assert "checked" not in context and "errors" not in context and "Demo b" in context

    assert run("install", "--project", project) == 0
    capsys.readouterr()
    assert run("status", "--project", project) == 0
    assert "Mode:     full" in capsys.readouterr().out
    full = json.loads(ready.settings.read_text("utf-8"))
    assert len(full["hooks"]["UserPromptSubmit"]) == 1 and len(full["hooks"]["Stop"]) == 2
    assert full["hooks"]["PostToolUse"] == [installer.desired_group("PostToolUse")]
    context = json.loads(installed(ready, "UserPromptSubmit", ready.payload(prompt="x")).stdout)
    assert "errors must be fixed before you finish." in context["hookSpecificOutput"]["additionalContext"]

    assert run("install", "--project", project, "--router-only") == 0  # full to router only
    assert "PostToolUse" not in json.loads(ready.settings.read_text("utf-8"))["hooks"]
    assert run("uninstall", "--project", project) == 0
    assert json.loads(ready.settings.read_text("utf-8")) == USER


def test_status_reports_enforcement_left_beside_router_only(ready, capsys):
    installer.install(ready.project, router_only=True)
    settings = json.loads(ready.settings.read_text("utf-8"))
    settings["hooks"]["Stop"] = [installer.desired_group("Stop")]
    put(ready, settings)
    assert run("status", "--project", str(ready.project)) == 1
    assert "unexpected SkillGate hook under Stop" in capsys.readouterr().out


def test_deleted_scripts_do_not_block(ready):
    installer.install(ready.project)
    for script in (ready.root / ".claude/hooks").glob("*.py"):
        script.unlink()
    for event in installer.HOOKS:
        done = installed(ready, event, ready.payload(prompt="x"))
        assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


def test_cli_route_and_lint(ready, monkeypatch, capsys):
    router = ready.root / "src/router"
    (router / "lint.py").write_text(
        "from types import SimpleNamespace as NS\n"
        "def lint_registry(d):\n"
        "    return [NS(level='warning', code='overlap', skills=['a', 'b'], message='too close ✓')]\n",
        encoding="utf-8",
    )
    def cli_run(*args):
        code = "import sys; sys.path.insert(0, sys.argv.pop(1)); from skillgate.cli import main; sys.exit(main())"
        return subprocess.run([sys.executable, "-I", "-c", code, str(ready.root / "src"), *args],
                              capture_output=True, env=ready.env, timeout=30)

    done = cli_run("lint")
    assert done.returncode == 0 and "too close ✓" in done.stdout.decode("utf-8")
    assert cli_run("lint", "--strict").returncode == 1
    assert json.loads(cli_run("lint", "--json").stdout)[0]["code"] == "overlap"
    assert b"demo" in cli_run("route", "x").stdout
    assert cli_run("bogus").returncode == 2


def test_dotenv_paths(ready, monkeypatch):
    (ready.root / ".env").write_text('SKILLGATE_LOG_DIR="my logs"\nSKILLGATE_STATE_DIR=other # note\n', "utf-8")
    paths._dotenv.cache_clear()
    assert paths.log_dir() == ready.root / "my logs"
    assert paths.state_dir() == ready.root / "other"
    monkeypatch.setenv("SKILLGATE_LOG_DIR", str(ready.project))
    assert paths.log_dir() == ready.project
