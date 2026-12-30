"""The hook scripts as real processes: exit codes, JSON shapes and state."""

import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor

import pytest


def silent(done):
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


def test_route_injects_only_the_winner(home):
    done = home.prompt("build ünïcode")
    assert done.returncode == 0 and done.stderr == b""
    output = json.loads(done.stdout)
    assert set(output) == {"hookSpecificOutput"}
    inner = output["hookSpecificOutput"]
    assert inner["hookEventName"] == "UserPromptSubmit"
    assert "demo" in inner["additionalContext"] and "Demo bödy ✓" in inner["additionalContext"]
    assert "second" not in inner["additionalContext"]
    state = home.state()
    assert set(state) == {"session_id", "prompt_id", "cwd", "active_skill", "files", "baselines", "stop_blocks", "updated_at"}
    assert (state["active_skill"], state["files"], state["stop_blocks"]) == ("demo", [], 0)


def test_the_record_has_the_skill_but_not_the_prompt(home):
    home.prompt("build ünïcode")
    [line] = (home.root / "logs" / "used.jsonl").read_text("utf-8").splitlines()
    job = json.loads(line)
    assert (job["skill"]["name"], job["what"]) == ("demo", "given") and "build" not in line


def test_context_is_capped(home):
    done = home.prompt(env={"STUB_LINES": "5000"})
    context = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert 9_000 < len(context) <= 9_500
    assert context.endswith("shortened by SkillAsk.]")


def test_no_winner_is_silent_and_clears_previous_skill(home):
    home.prompt()
    silent(home.prompt("nothing", prompt_id="p2"))
    assert home.state()["active_skill"] is None and home.state()["prompt_id"] == "p2"


@pytest.mark.parametrize("prompt", ["crash", "exit2"])
def test_router_failure_is_open_logged_and_clears_state(home, prompt):
    home.prompt()
    silent(home.prompt(prompt, prompt_id="p2"))
    assert home.state()["active_skill"] is None
    assert "[route]" in home.errors()


def test_hanging_router_gives_up(home):
    started = time.monotonic()
    silent(home.prompt("hang"))
    assert time.monotonic() - started < 11
    assert "gave up" in home.errors()


@pytest.mark.parametrize("script", ["route_skill", "audit_output", "enforce_gate"])
@pytest.mark.parametrize("payload", [b"", b"{nope", b"[1]", b"\xff\xfe\x00", b"{}", b'{"session_id": 5, "tool_input": "x"}'])
def test_bad_stdin_never_blocks(home, script, payload):
    done = home.raw(script, payload)
    assert done.returncode == 0
    if script != "route_skill":
        assert done.stdout == b""


@pytest.mark.parametrize("script", ["route_skill", "audit_output", "enforce_gate"])
def test_missing_code_fails_open(home, script):
    shutil.rmtree(home.root / "src/skillask")
    (home.root / "src/skillask.py").write_text("raise SystemExit(2)", encoding="utf-8")
    done = home.raw(script, home.payload())
    assert done.returncode == 0 and done.stdout == b""


def test_missing_router_fails_open(home):
    (home.root / "src/router/__init__.py").write_text("import not_a_module", encoding="utf-8")
    silent(home.prompt())
    assert "not_a_module" in home.errors()


def test_bom_is_accepted(home):
    done = home.raw("route_skill", b"\xef\xbb\xbf" + home.payload(prompt="x"))
    assert b"additionalContext" in done.stdout


def test_disabled_by_env_and_dotenv(home):
    silent(home.prompt(env={"SKILLASK_DISABLED": "1"}))
    (home.root / ".env").write_text("SKILLASK_DISABLED=1  # off\n", encoding="utf-8")
    silent(home.prompt())
    assert home.prompt(env={"SKILLASK_DISABLED": "0"}).stdout


def test_post_tool_use_error_and_warning_shapes(home):
    home.prompt()
    bad = home.write("a.txt", "ok\r\nfoo bar\r\n")
    output = json.loads(home.edited(bad).stdout)
    assert set(output) == {"decision", "reason"} and output["decision"] == "block"
    assert f"{bad}:2 no-foo Remove foo." in output["reason"] and "Avoid bar. (warning, optional)" in output["reason"]

    warn = home.write("b.txt", "bar")
    output = json.loads(home.edited(warn, tool="Edit").stdout)
    assert output["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    assert "no-bar" in output["hookSpecificOutput"]["additionalContext"]

    silent(home.edited(home.write("c.txt", "fine")))
    silent(home.edited(bad, tool="Read"))
    assert [os.path.basename(f) for f in home.state()["files"]] == ["a.txt", "b.txt", "c.txt"]


def test_relative_path_is_resolved_against_cwd(home):
    home.prompt()
    home.write("a.txt", "foo")
    assert b"no-foo" in home.edited("a.txt").stdout


def test_parallel_edits_are_all_tracked(home):
    home.prompt()
    files = [home.write(f"f{i}.txt", "ok") for i in range(12)]
    with ThreadPoolExecutor(12) as pool:
        for done in pool.map(home.edited, files):
            silent(done)
    assert len(home.state()["files"]) == 12
    assert [p.name for p in (home.root / ".skillask/state").iterdir()] == ["s1.json"]


def test_stop_blocks_twice_then_lets_go(home):
    home.prompt()
    path = home.write("a.txt", "ok\nfoo\n")
    home.edited(path)
    for count in (1, 2):
        done = home.stop()
        assert done.returncode == 2 and done.stdout == b""
        assert f"{path}:2 no-foo Remove foo." in done.stderr.decode("utf-8")
        assert home.state()["stop_blocks"] == count
    silent(home.stop())
    events = [json.loads(x)["event"] for x in (home.root / "logs/gate.jsonl").read_text("utf-8").splitlines()]
    assert events == ["blocked", "blocked", "unresolved"]
    # The same prompt keeps its count; a new prompt starts again.
    home.prompt()
    assert home.state()["stop_blocks"] == 2
    home.prompt(prompt_id="p2")
    home.edited(path, prompt_id="p2")
    assert home.stop(prompt_id="p2").returncode == 2


def test_stop_reads_the_disk_again(home):
    home.prompt()
    path = home.write("a.txt", "foo")
    home.edited(path)
    path.write_text("fixed outside the Edit tool", encoding="utf-8")
    silent(home.stop())
    path.write_text("foo", encoding="utf-8")
    assert home.stop().returncode == 2
    path.unlink()
    silent(home.stop())


def test_stop_ignores_warnings_untracked_and_stale_state(home):
    home.prompt()
    home.write("untracked.txt", "foo")
    home.edited(home.write("w.txt", "bar"))
    silent(home.stop())
    home.edited(home.write("a.txt", "foo"))
    silent(home.stop(prompt_id="other"))
    silent(home.stop(session_id="other"))
    assert home.stop().returncode == 2


def test_stop_list_is_capped(home):
    home.prompt()
    home.edited(home.write("a.txt", "foo\n" * 40))
    lines = home.stop().stderr.decode().strip().splitlines()
    assert len(lines) == 27 and lines[-1] == "... and 15 more"


def test_stop_does_not_block_if_the_count_cannot_be_saved(home):
    home.prompt()
    home.edited(home.write("a.txt", "foo"))
    lock = home.root / ".skillask/state/s1.json.lock"
    lock.touch()
    os.utime(lock, (time.time() + 60, time.time() + 60))
    silent(home.stop())
    assert "locked" in home.errors()


def test_skillask_fixtures_binary_and_large_files_are_skipped(home):
    home.prompt()
    for folder in ("tests", "benchmarks/x", "registry/skills"):
        path = home.root / folder / "a.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("foo", encoding="utf-8")
        silent(home.edited(path))
    silent(home.edited(home.write("bin.txt", "foo\0")))
    silent(home.edited(home.write("big.txt", "foo " * 140_000)))
    silent(home.stop())


def test_runaway_regex_cannot_block(home):
    home.prompt()
    path = home.write("a.slow", "a" * 60 + "!")
    started = time.monotonic()
    done = home.edited(path)
    assert done.returncode in (0, 1) and done.stdout == b""
    assert time.monotonic() - started < 10  # the installed hook timeout


def test_unusual_session_ids_stay_in_the_state_folder(home):
    for session in ("../../evil", "a/b", "a_b", "CON", "x" * 400):
        assert home.prompt(session_id=session).stdout
    files = [p for p in home.root.rglob("*.json") if (home.root / "src") not in p.parents]
    assert len(files) == 5 and all(p.parent == home.root / ".skillask/state" for p in files)


def test_old_state_is_pruned_but_foreign_json_is_kept(home):
    home.prompt(session_id="old")
    folder = home.root / ".skillask/state"
    (folder / "foreign.json").write_text('{"files": []}', encoding="utf-8")
    past = time.time() - 30 * 24 * 3600
    for name in ("old.json", "foreign.json"):
        os.utime(folder / name, (past, past))
    home.prompt()
    assert sorted(p.name for p in folder.iterdir()) == ["foreign.json", "s1.json"]
