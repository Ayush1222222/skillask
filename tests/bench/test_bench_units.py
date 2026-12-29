import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import bench_arms
import bench_latency
import bench_proc
import bench_score
import bench_stream
import bench_tasks

BODY = "# Alpha\n\nThis body line is long enough to identify the skill.\n"


def skill(sid="alpha", rules=()):
    return bench_arms.RegistrySkill(sid, "skill", "Does alpha.", ("fix alpha",),
                                    ("Do NOT route here if beta.",), tuple(rules), BODY)


SKILLS = {"alpha": skill(), "beta": skill("beta")}
OK = bench_proc.ProcResult(0, False, 1000.0)
POS = bench_tasks.Task("pos", "do it", "alpha", {"seed.css": "BAD\n"})
NEG = bench_tasks.Task("neg", "17*24", None)


def stream_from(tmp_path, *events):
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events) + "\nnot json\n", encoding="utf-8")
    return bench_stream.parse_stream(path)


def init(tools=bench_proc.ALLOWED_TOOLS, skills=()):
    return {"type": "system", "subtype": "init", "tools": list(tools), "skills": list(skills), "model": "m"}


def tool_use(uid, name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": uid, "name": name, "input": inp}]}}


def result(**kw):
    return {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.01, "num_turns": 2,
            "usage": {"input_tokens": 1, "cache_creation_input_tokens": 20, "cache_read_input_tokens": 300,
                      "output_tokens": 9}, **kw}


def prompt_hook(context):
    out = json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}})
    return {"type": "system", "subtype": "hook_response", "hook_event": "UserPromptSubmit", "stdout": out}


# ---------- tasks ----------

def test_task_set_shape():
    assert len(bench_tasks.TASKS) == 8
    assert sum(t.positive for t in bench_tasks.TASKS) == 5
    assert [t.positive for t in bench_tasks.select_tasks(3)].count(True) == 2
    for task in bench_tasks.TASKS:
        for other in bench_tasks.TASKS:
            if other.expected_skill:
                assert other.expected_skill not in task.prompt
                assert other.expected_skill.replace("-", " ") not in task.prompt.lower()
    with pytest.raises(ValueError):
        bench_tasks.select_tasks(ids=["nope"])


# ---------- processes ----------

def test_child_env_drops_session_state_but_keeps_auth():
    env = bench_proc.child_env({"CLAUDE_CODE_SIMPLE": "1", "CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "x",
                                "AI_AGENT": "x", "SKILLGATE_DISABLED": "1", "ANTHROPIC_BASE_URL": "u",
                                "CLAUDE_CONFIG_DIR": "d", "PATH": "p"}, SKILLGATE_LOG_DIR="l")
    assert env == {"ANTHROPIC_BASE_URL": "u", "CLAUDE_CONFIG_DIR": "d", "PATH": "p", "SKILLGATE_LOG_DIR": "l"}


def test_timeout_kills_grandchildren(tmp_path):
    marker = tmp_path / "alive"
    child = f"import time,pathlib\ntime.sleep(4)\npathlib.Path({str(marker)!r}).write_text('x')"
    parent = f"import subprocess,sys,time\nsubprocess.Popen([sys.executable,'-c',{child!r}])\ntime.sleep(60)"
    start = time.monotonic()
    run = bench_proc.run_bounded([sys.executable, "-c", parent], cwd=tmp_path, env=bench_proc.child_env(),
                                 stdin="", stdout_path=tmp_path / "o", stderr_path=tmp_path / "e", timeout=2)
    assert run.timed_out and time.monotonic() - start < 20
    time.sleep(4)
    assert not marker.exists()


def test_stdin_reaches_the_child(tmp_path):
    run = bench_proc.run_bounded([sys.executable, "-c", "import sys;print(len(sys.stdin.buffer.read()))"],
                                 cwd=tmp_path, env=bench_proc.child_env(), stdin="héllo",
                                 stdout_path=tmp_path / "o", stderr_path=tmp_path / "e", timeout=20)
    assert run.returncode == 0 and (tmp_path / "o").read_text().strip() == "6"


# ---------- arms ----------

def test_arm_a_skill_file_is_a_fair_listing(tmp_path):
    bench_arms.install_arm_a(tmp_path, [skill()])
    text = (tmp_path / ".claude/skills/alpha/SKILL.md").read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---")[1])
    assert front["name"] == "alpha"
    for part in ("Does alpha.", "fix alpha", "Do NOT route here if beta."):
        assert part in front["description"]
    assert BODY.strip() in text


def test_read_registry(tmp_path):
    (tmp_path / "alpha.md").write_text("---\nid: alpha\nname: A\ndescription: d\n---\nbody\n", encoding="utf-8")
    [one] = bench_arms.read_registry(tmp_path)
    assert (one.id, one.body, one.rules) == ("alpha", "body\n", ())
    (tmp_path / "broken.md").write_text("no frontmatter", encoding="utf-8")
    with pytest.raises(ValueError):
        bench_arms.read_registry(tmp_path)


# ---------- stream ----------

def test_stream_counts_tool_uses_once_and_takes_usage_from_result(tmp_path):
    use = tool_use("t1", "Skill", skill="alpha")
    s = stream_from(tmp_path, init(), use, use, result(), {"type": "system", "subtype": "task_summary"})
    assert [c["skill"] for c in s.skill_calls()] == ["alpha"]
    assert s.bad_lines == 1
    assert bench_stream.usage_of(s)["total_input_tokens"] == 321


def test_injected_context_is_found_inside_hook_stdout(tmp_path):
    event = prompt_hook("hello")
    s = stream_from(tmp_path, {**event, "output": event["stdout"]})  # the CLI sends both fields
    assert s.injected_contexts() == ["hello"]
    other = {"type": "system", "subtype": "hook_response", "hook_event": "PostToolUse",
             "stdout": prompt_hook("no")["stdout"]}
    assert stream_from(tmp_path, other).injected_contexts() == []


def test_stop_block_feedback_is_counted(tmp_path):
    # Shape recorded from Claude Code 2.1.353.
    block = {"type": "user", "isSynthetic": True, "hook_feedback": {"event": "Stop", "text_at": 20}, "message": {
        "role": "user", "content": [{"type": "text", "text": "Stop hook feedback:\n[python hook.py]: fix a.txt"}]}}
    assert len(stream_from(tmp_path, block).hook_feedback) == 1


# ---------- status ----------

@pytest.mark.parametrize("arm,events,proc,expected", [
    ("A", [init(skills=["alpha", "beta"]), result()], OK, "ok"),
    ("A", [init(skills=["alpha"]), result()], OK, "invalid"),
    ("A", [init(tools=[*bench_proc.ALLOWED_TOOLS, "Bash"], skills=["alpha", "beta"]), result()], OK, "invalid"),
    ("A", [init(skills=["alpha", "beta"]), prompt_hook("x"), result()], OK, "invalid"),
    ("B", [init(), prompt_hook("x"), result()], OK, "ok"),
    ("B", [init(), result()], OK, "invalid"),
    ("B", [init(skills=["alpha"]), prompt_hook("x"), result()], OK, "invalid"),
    ("B", [init()], bench_proc.ProcResult(1, True, 1), "timeout"),
    ("B", [init()], bench_proc.ProcResult(1, False, 1), "error"),
    ("B", [init(), prompt_hook("x"), result(subtype="error_max_budget_usd", is_error=True)], OK, "budget"),
    ("B", [init(), prompt_hook("x"), result(is_error=True)], OK, "error"),
])
def test_classify(tmp_path, arm, events, proc, expected):
    assert bench_score.classify(arm, proc, stream_from(tmp_path, *events), set(SKILLS), [{}])[0] == expected


def test_hook_failures_come_from_log_and_exit_codes(tmp_path):
    (tmp_path / "hook_errors.log").write_text(
        "2026-01-01T00:00:00 [route] Traceback (most recent call last):\n  File x\n2026-01-01T00:00:01 [gate] gave up\n")
    events = [{**prompt_hook("x"), "exit_code": code} for code in (0, 1, 2)]
    assert bench_score.hook_failures(stream_from(tmp_path, *events), tmp_path) == 3


# ---------- activation ----------

def test_arm_a_activation_separates_builtin_and_failed(tmp_path):
    denied = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t3", "is_error": True}]}}
    s = stream_from(tmp_path, tool_use("t1", "Skill", skill="alpha"), tool_use("t2", "Skill", skill="dataviz"),
                    tool_use("t3", "Skill", skill="beta"), denied)
    act = bench_score.activation("A", POS, s, [], SKILLS)
    assert (act["skills"], act["builtin_skills"], act["failed_skill_calls"]) == (["alpha"], ["dataviz"], ["beta"])
    assert act["correct"]
    assert not bench_score.activation("A", NEG, s, [], SKILLS)["correct"]


def test_arm_b_needs_route_and_injection(tmp_path):
    routes = [{"selected_skills": ["alpha"], "latency_ms": 5}]
    injected = stream_from(tmp_path, prompt_hook("Use alpha\n" + BODY))
    assert bench_score.activation("B", POS, injected, routes, SKILLS)["correct"]
    missing = bench_score.activation("B", POS, stream_from(tmp_path, prompt_hook("alpha only")), routes, SKILLS)
    assert missing["skills"] == [] and missing["selected_not_injected"] == ["alpha"]
    assert bench_score.activation("B", POS, injected, [], SKILLS)["injected_without_route"]


def test_arm_b_overhead_includes_rule_feedback(tmp_path):
    feedback = {**prompt_hook("f" * 40), "hook_event": "PostToolUse"}
    s = stream_from(tmp_path, prompt_hook("c" * 400), feedback, feedback)
    got = bench_score.skill_overhead("B", {"skills": []}, s, SKILLS, 999)
    assert (got["loaded_est"], got["feedback_est"], got["total_est"]) == (100, 20, 120)


# ---------- violations ----------

RULES = [{"id": "no-bad", "files": ["*.css"], "severity": "error"}]


def fake_check(path, rules, content=None):
    return [SimpleNamespace(line=i, rule_id="no-bad", severity="error")
            for i, line in enumerate((content or "").splitlines(), 1) if "BAD" in line]


def test_violation_states(tmp_path):
    skills = {"alpha": skill(rules=RULES)}
    (tmp_path / "seed.css").write_text("BAD\nBAD\nok\n")
    (tmp_path / "notes.txt").write_text("BAD")
    check = lambda changed, task=POS: bench_score.violations(task, tmp_path, changed, skills, fake_check)  # noqa: E731
    scored = check(["notes.txt", "seed.css"])
    assert (scored["state"], scored["errors"], scored["seed_errors"], scored["files_covered"]) == ("scored", 2, 1, 1)
    assert scored["lines"] == 3
    assert check([])["state"] == "no_output"
    assert check(["notes.txt"])["state"] == "not_covered"
    assert check([], NEG)["state"] == "not_applicable"


def test_unparseable_python_is_flagged(tmp_path):
    (tmp_path / "a.py").write_text("def broken(:\n")
    rules = [{"id": "no-bad", "files": ["*.py"], "severity": "error"}]
    got = bench_score.violations(POS, tmp_path, ["a.py"], {"alpha": skill(rules=rules)}, fake_check)
    assert got["errors"] == 0 and got["syntax_errors"] == ["a.py"]


def test_snapshot_ignores_config_and_unchanged_files(tmp_path):
    (tmp_path / "a.txt").write_text("1")
    (tmp_path / ".claude").mkdir()
    before = bench_score.snapshot(tmp_path)
    (tmp_path / ".claude" / "settings.json").write_text("{}")
    (tmp_path / "b.txt").write_text("2")
    assert bench_score.changed_files(before, bench_score.snapshot(tmp_path)) == ["b.txt"]


# ---------- latency ----------

def test_percentiles_and_command_split():
    assert bench_latency.percentile([], 0.5) is None
    assert bench_latency.percentile([1, 2, 3, 4], 0.5) == 2.5
    assert bench_latency.percentile(list(range(101)), 0.95) == 95
    assert bench_latency.split_command({"command": r'"D:\a b\python.exe" "D:\x\r.py" --flag'}) == [
        r"D:\a b\python.exe", r"D:\x\r.py", "--flag"]
    assert bench_latency.split_command({"command": r"D:\a b\python.exe", "args": ["-c", "x y"]}) == [
        r"D:\a b\python.exe", "-c", "x y"]
