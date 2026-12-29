"""SKILLGATE_MODE=name: one line instead of the skill text, and rules only once Claude opens the file."""

import json

import pytest

NAME = {"SKILLGATE_MODE": "name"}


def said(done):
    assert done.returncode == 0 and done.stderr == b""
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def copy(home, name="demo.md"):
    return home.root / ".skillgate/state/named" / name


def read(home, path, **fields):
    data = home.payload(hook_event_name="PostToolUse", tool_name="Read", tool_input={"file_path": str(path)}, tool_response={}, **fields)
    done = home.raw("audit_output", data, **NAME)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


def test_loading_is_still_the_default(home):
    assert said(home.prompt()) == said(home.prompt(env={"SKILLGATE_MODE": "something else"}))
    assert "Demo b\u00f6dy" in said(home.prompt()) and home.state()["active_skill"] == "demo"
    assert "named" not in home.state()


def test_naming_sends_one_line_and_activates_nothing(home):
    text = said(home.prompt(env=NAME))
    assert "\n" not in text and "Demo Skill" in text and str(copy(home)) in text
    assert "Demo b\u00f6dy" not in text
    assert home.state()["active_skill"] is None and home.state()["named"]["id"] == "demo"
    assert home.edited(home.write("a.txt", "foo")).stdout == b""


@pytest.mark.parametrize("name, active", [("demo.md", "demo"), ("other.md", None)])
def test_only_reading_the_named_file_turns_its_rules_on(home, name, active):
    home.prompt(env=NAME)
    read(home, copy(home, name))
    assert home.state()["active_skill"] == active
    blocked = b'"block"' in home.edited(home.write("a.txt", "foo")).stdout
    assert blocked == (active is not None)


def test_a_read_from_an_older_message_does_not_count(home):
    home.prompt(env=NAME)
    read(home, copy(home), prompt_id="p0")
    assert home.state()["active_skill"] is None


def test_nothing_is_said_when_no_skill_fits(home):
    done = home.prompt("nothing", env=NAME)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


def test_claude_is_never_pointed_at_the_rules(home):
    home.with_real_router()
    text = said(home.prompt("make this Dockerfile smaller and safer", env={**NAME, "SKILLGATE_EMBEDDINGS": "off"}))
    path = home.state()["named"]["path"]
    assert path in text and str(home.root / "registry") not in text
    shown = open(path, encoding="utf-8").read()
    raw = (home.root / "registry/skills" / f"{home.state()['named']['id']}.md").read_text(encoding="utf-8")
    assert "verification_rules" in raw and "verification_rules" not in shown and "pattern:" not in shown
    assert raw.split("\n---\n", 1)[1].strip() in shown
