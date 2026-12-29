"""Diff-scoped enforcement: only violations beyond the original content count."""

import json

import pytest

from skillgate.verifier import make_baseline, new_violations, violations_beyond


def rule(kind="regex", pattern="foo", name="r", **extra):
    return {"id": name, "type": kind, "pattern": pattern, "message": "m", "severity": "error", **extra}


def new(before, after, *rules, name="a.txt"):
    return [v.line for v in new_violations(name, rules or [rule()], before, after)]


def test_old_violations_are_matched_by_text_and_count():
    assert new(None, "foo") == [1]
    assert new("foo", "foo") == []
    assert new("a\nfoo\n", "a\n\nb\n\r\n    foo\r\n") == []  # moved, indented, CRLF
    assert new("foo\n", "foo\nfoo\n") == [2]
    assert new("foo\nfoo\n", "foo\n") == []
    assert new("foo = 1\n", "foo = 2\n") == [1]  # a changed line counts as new
    assert new("foo foo", "foo foo foo") == [1, 1, 1]
    assert new("", "foo") == [1] and new(" \n", "foo") == [1]


def test_lines_that_only_differ_after_the_excerpt_are_different():
    assert new("foo" + "x" * 300 + "1", "foo" + "x" * 300 + "2") == [1]


def test_regex_max_and_required():
    limit = rule("regex_max", max=1)
    assert new("foo", "foo\nfoo", limit) == [2]
    assert new("foo\nfoo\nfoo", "x\nfoo\nfoo\nfoo", limit) == []
    assert new("foo\nfoo\nfoo", "foo\nfoo", limit) == []
    assert new("foo\nfoo", "foo\nfoo\nfoo", limit) == [2]
    required = rule("regex_required")
    assert new("bar", "baz", required) == []
    assert new("foo", "baz", required) == [1]
    assert new(None, "baz", required) == [1] and new("", "baz", required) == [1]


def test_python_ast():
    check = {"id": "e", "type": "python_ast", "check": "bare_except", "files": ["*.py"], "message": "m"}
    old = "try:\n  a\nexcept:\n  b\n"
    assert new(old, "import x\n" + old, check, name="a.py") == []
    assert len(new(old, old + old, check, name="a.py")) == 1
    # The original could not be parsed, so its violations are unknown and must not block.
    assert new(old + "def (", old, check, name="a.py") == []
    assert new(old + "foo def (", old + "foo", check, rule(), name="a.py") == [5]


def test_shared_rule_ids_and_oversized_original():
    pair = [rule(), rule("regex_max", "bar", max=0), rule(pattern="baz")]
    assert new("foo\nbar\n", "foo\nbar\nbaz", *pair) == [3]
    assert new("foo\n" * 200_000, "foo\nfoo") == []


def test_baseline_survives_json():
    rules = [rule(), rule("regex_max", "o", "m", max=1), rule("regex_required", "zzz", "q")]
    baseline = json.loads(json.dumps(make_baseline("a.txt", rules, "foo\nsecret foo")))
    assert "secret" not in json.dumps(baseline)
    assert violations_beyond("a.txt", rules, baseline, "foo\nsecret foo") == []


# --------------------------------------------------------------------------- through the hooks


def silent(done):
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


@pytest.mark.parametrize("tool", ["Edit", "Write"])
def test_old_violations_do_not_block_but_new_ones_do(home, tool):
    home.prompt()
    old = "foo old\nx\n"
    path = home.write("a.txt", "new\n" + old)
    silent(home.edited(path, tool, before=old))
    silent(home.stop())
    # The second edit's original already holds the first edit; the first baseline stays.
    path = home.write("a.txt", "new\nfoo added\n" + old)
    reason = json.loads(home.edited(path, tool, before="new\n" + old).stdout)["reason"]
    assert f"{path}:2 no-foo" in reason and ":3 no-foo" not in reason
    home.write("a.txt", "new\nfoo added\n" + old + "y")
    assert home.edited(path, tool, before="new\nfoo added\n" + old).stdout
    done = home.stop()
    assert done.returncode == 2 and done.stderr.count(b"no-foo") == 1
    home.write("a.txt", old)
    silent(home.stop())
    # The next prompt takes a new baseline.
    home.write("a.txt", "foo added\n" + old)
    home.prompt(prompt_id="p2")
    silent(home.edited(path, tool, before="foo added\n" + old, prompt_id="p2"))
    silent(home.stop(prompt_id="p2"))


@pytest.mark.parametrize("response", [
    {}, "text", {"originalFile": None, "type": "update"}, {"originalFile": 5},
])
def test_unknown_original_does_not_block_and_is_logged(home, response):
    home.prompt()
    path = home.write("a.txt", "foo")
    silent(home.edited(path, response=response))
    silent(home.stop())
    assert "original content unavailable" in home.errors()
    home.write("a.txt", "foo\nfoo later")  # what comes after is known to be new
    assert b":2 no-foo" in home.edited(path, before="foo").stdout
    assert home.stop().returncode == 2


def test_edit_without_original(home):
    home.prompt()
    path = home.write("a.txt", "foo")
    silent(home.raw("audit_output", home.payload(
        tool_name="Edit", tool_input={"file_path": str(path), "old_string": "z"}, tool_response={"originalFile": None})))
    assert home.edited(home.write("b.txt", "foo"), "Edit").stdout  # an empty old_string creates the file


def test_state_from_an_older_version(home):
    home.prompt()
    path = home.write("a.txt", "foo")
    file = home.root / ".skillgate/state/s1.json"
    state = home.state()
    del state["baselines"]
    file.write_text(json.dumps({**state, "files": [str(path)]}), encoding="utf-8")
    silent(home.stop())
    assert "no baseline" in home.errors()
    home.write("a.txt", "foo\nfoo 2")
    assert b":2 no-foo" in home.edited(path, before="foo").stdout
    assert home.state()["files"] == [str(path)]


def test_no_skill_means_no_baseline(home):
    home.prompt("nothing")
    silent(home.edited(home.write("a.txt", "foo")))
    assert home.state()["baselines"] == {} and len(home.state()["files"]) == 1
