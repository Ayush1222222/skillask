"""Eval B harness and evaluator 1 against a fake claude. No model calls; only old or made-up prompts."""
import json
import sys
from collections import Counter
from pathlib import Path

import bench_arms
import eval_checks as checks
import eval_common as common
import eval_e2e as e2e
import pytest
from bench_proc import ProcResult, claude_command
from bench_stream import Stream

FAKE = '''
import json, os, pathlib, sys
prompt = sys.stdin.buffer.read().decode("utf-8")
session = sys.argv[sys.argv.index("--session-id") + 1]
settings = pathlib.Path(".claude/settings.json")
hooks = json.loads(settings.read_text())["hooks"] if settings.exists() else {}
arm = "A" if not hooks else "B" if len(hooks) == 1 else "C"
mode = os.environ.get("FAKE_MODE", "")
state = pathlib.Path(os.environ["FAKE_STATE"])
with (state / "calls.txt").open("a") as f: f.write(arm + "\\n")
emit = lambda e: print(json.dumps(e), flush=True)
def hook(event, **kw): emit({"type": "system", "subtype": "hook_response", "hook_event": event, "exit_code": 0, "stdout": "", "stderr": "", **kw})
positive = "17" not in prompt
if arm != "A":
    logs = pathlib.Path(os.environ["SKILLGATE_LOG_DIR"]); logs.mkdir(parents=True, exist_ok=True)
    chosen = ["frontend-deslop"] if positive else []
    if mode != "crash": (logs / "routes.jsonl").write_text(json.dumps({"session_id": session, "selected_skills": chosen}))
    body = pathlib.Path(os.environ["FAKE_BODY"]).read_text(encoding="utf-8")
    text = "skill frontend-deslop. " + ("Files are checked against its rules. " if arm == "C" or mode == "leak" else "") + body
    out = json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}) if positive else ""
    hook("UserPromptSubmit", stdout=out, output=out)
emit({"type": "system", "subtype": "init", "model": "fake-1", "session_id": session,
      "tools": ["Skill", "Read", "Write", "Edit", "Glob", "Grep"],
      "skills": [p.name for p in pathlib.Path(".claude/skills").glob("*")] if arm == "A" else ["debug"]})
emit({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "overageStatus": "rejected"}})
if mode == "limit" and arm == "B" and not (state / "limited").exists():
    (state / "limited").write_text("x")
    emit({"type": "result", "subtype": "success", "is_error": True, "result": "API Error: 529 Overloaded", "total_cost_usd": 0.001})
    sys.exit(1)
if mode == "window":
    emit({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": 9999999999}})
    emit({"type": "result", "subtype": "success", "is_error": True, "result": "limit", "total_cost_usd": 0})
    sys.exit(1)
if positive:
    pathlib.Path("pricing.html").write_text("<p>" + arm + "</p>" + "x" * 5000, encoding="utf-8")
    emit({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Write", "input": {"file_path": "pricing.html"}}]}})
    if arm == "C":
        out = json.dumps({"decision": "block", "reason": "fix the file"})
        hook("PostToolUse", stdout=out, output=out)
        hook("Stop", exit_code=2, stderr="still broken")
if arm == "C": hook("Stop")
emit({"type": "result", "subtype": "success", "is_error": False, "result": "done " + "y" * 2000, "num_turns": 2,
      "total_cost_usd": 0.01, "usage": {"input_tokens": 10, "output_tokens": 5}})
'''


@pytest.fixture
def fake(tmp_path, monkeypatch):
    script, state = tmp_path / "fake.py", tmp_path / "state"
    script.write_text(FAKE, encoding="utf-8")
    state.mkdir()
    body = next(s for s in bench_arms.read_registry(common.REGISTRY) if s.id == "frontend-deslop").body
    (tmp_path / "body.md").write_text(body, encoding="utf-8")

    def install(ws, env, python=None, extra=()):
        events = ["UserPromptSubmit"] if "--router-only" in extra else ["UserPromptSubmit", "PostToolUse", "Stop"]
        (ws / ".claude").mkdir(parents=True)
        (ws / ".claude" / "settings.json").write_text(json.dumps({"hooks": dict.fromkeys(events, [])}))

    monkeypatch.setattr(bench_arms, "install_arm_b", install)
    monkeypatch.setattr(e2e, "find_claude", lambda: sys.executable)
    monkeypatch.setattr(e2e, "claude_command", lambda exe, **kw: [exe, str(script), *claude_command(exe, **kw)[1:]])
    monkeypatch.setattr(e2e, "daemon_running", lambda: False)
    monkeypatch.setattr(e2e, "reset_wait", lambda s: 0 if not any(r.get("status") == "rejected" for r in s.rate_limits) else None)
    for key, value in {"FAKE_STATE": state, "FAKE_BODY": tmp_path / "body.md"}.items():
        monkeypatch.setenv(key, str(value))
    return tmp_path


def run(fake, *extra, tasks="pricing-page,neg-arithmetic", runs="1", cap="0.05"):
    return e2e.main(["--fixture-tasks", tasks, "--model", "haiku", "--runs", runs, "--cap", cap, "--workers", "2",
                     "--out-dir", str(fake / "out"), *extra])


def saved(fake, name=e2e.RESULTS_NAME):
    return json.loads((fake / "out" / name).read_text(encoding="utf-8"))


def test_three_arms_end_to_end(fake):
    assert run(fake) == 0
    results, outputs = saved(fake), saved(fake, e2e.OUTPUTS_NAME)
    assert results["meta"]["fixture"] is True and results["not_run"] == []
    runs = {r["key"]: r for r in results["runs"]}
    assert [r["status"] for r in runs.values()] == ["ok"] * 6, [r["status_detail"] for r in runs.values()]
    a, b, c = (runs[f"haiku/pricing-page/r1/{arm}"] for arm in "ABC")
    assert (a["activation"]["skills"], a["activation"]["missed_gold"]) == ([], ["frontend-deslop"])
    assert b["activation"]["correct"] and c["activation"]["coverage"] == 1.0
    assert (b["stop_blocks"], c["stop_blocks"], c["feedback_messages"]) == (0, 1, 2)
    assert a["tokens"]["listing_est"] > 1000 and b["tokens"]["listing_est"] == 0 and b["tokens"]["injected_est"] > 100
    negatives = [runs[f"haiku/neg-arithmetic/r1/{arm}"] for arm in "ABC"]
    assert all(n["activation"]["correct"] and n["activation"]["coverage"] is None for n in negatives)
    out = outputs["runs"][a["key"]]
    assert len(out["files"]["pricing.html"]) > 5000 and len(out["answer"]) > 2000  # complete, not shortened
    assert results["spend"]["runs_usd"] == pytest.approx(0.06)


def test_results_are_never_replaced_and_resume_keeps_them(fake):
    assert run(fake) == 0
    calls = fake / "state" / "calls.txt"
    before = calls.read_text()
    assert run(fake) == 1  # refuses without --resume
    results = saved(fake)
    results["runs"] = [r for r in results["runs"] if r["key"] != "haiku/pricing-page/r1/B"]
    results["runs"][0]["status"] = "timeout"  # a bad outcome is still an outcome
    common.write_json_atomic(fake / "out" / e2e.RESULTS_NAME, results)
    assert run(fake, "--resume") == 0
    assert calls.read_text() == before + "B\n"
    assert Counter(r["status"] for r in saved(fake)["runs"]) == {"ok": 5, "timeout": 1}
    with pytest.raises(SystemExit, match="effort"):
        run(fake, "--resume", "--effort", "low")


def test_budget_stops_launching_whole_triples(fake):
    assert run(fake, "--budget", "0.2", "--judge-reserve", "0.02", "--workers", "1") == 0
    results = saved(fake)
    # Three caps (0.15) fit once; after 0.03 was spent another three caps still fit 0.18.
    assert len(results["runs"]) == 6
    assert run(fake, "--resume", tasks="pricing-page,neg-arithmetic") == 0


def test_exhausted_budget_is_reported(fake):
    assert run(fake, "--budget", "0.17", "--judge-reserve", "0.0", "--workers", "1", runs="2") == 0
    results = saved(fake)
    assert len(results["runs"]) == 3 and len(results["not_run"]) == 9
    assert {n["reason"] for n in results["not_run"]} == {"budget"}
    assert {r["task"] for r in results["runs"]}.__len__() == 1  # one complete triple, no lopsided arms


def test_held_reservations_do_not_end_the_run(fake):
    """0.22 has no room for two triples at their caps, but plenty for what they really cost."""
    assert run(fake, "--budget", "0.22", "--judge-reserve", "0") == 0
    results = saved(fake)
    assert len(results["runs"]) == 6 and results["not_run"] == []


def test_budget_never_waits_when_told_not_to():
    budget = e2e.Budget(1.0)
    assert budget.reserve(0.8) and not budget.reserve(0.5, wait=False) and not budget.exhausted
    budget.settle(0.8, 0.7)
    assert not budget.reserve(0.5) and budget.exhausted and not budget.reserve(0.1)


def test_infrastructure_failure_is_rerun_once_and_logged(fake, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "limit")
    assert run(fake, "--workers", "1", tasks="pricing-page") == 0
    results = saved(fake)
    assert [r["status"] for r in results["runs"]] == ["ok"] * 3
    assert [e["key"] for e in results["infra_log"]] == ["haiku/pricing-page/r1/B"]
    assert next(r for r in results["runs"] if r["arm"] == "B")["infra_reruns"] == 1
    assert results["spend"]["runs_usd"] == pytest.approx(0.031)


def test_closed_usage_window_pauses_everything(fake, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "window")
    assert run(fake, "--workers", "1") == 3
    results = saved(fake)
    assert results["runs"] == [] and len(results["infra_log"]) == 1
    assert {n["reason"] for n in results["not_run"]} == {"usage limit"}
    monkeypatch.setenv("FAKE_MODE", "")
    assert run(fake, "--resume") == 0
    assert len(saved(fake)["runs"]) == 6


@pytest.mark.parametrize("mode, arm, status", [("leak", "B", "invalid"), ("crash", "B", "error"), ("crash", "C", "error")])
def test_wrong_arm_is_not_scored(fake, monkeypatch, mode, arm, status):
    monkeypatch.setenv("FAKE_MODE", mode)
    run(fake, tasks="pricing-page")
    runs = {r["arm"]: r for r in saved(fake)["runs"]}
    assert runs[arm]["status"] == status and runs["A"]["status"] == "ok"


def test_order_is_balanced():
    tasks = [{"id": str(i)} for i in range(12)]
    plan = e2e.triples(tasks, 2)
    assert Counter(order for *_, order in plan) == dict.fromkeys({"ABC", "ACB", "BAC", "BCA", "CAB", "CBA"}, 4)
    by_task = {}
    for task, _, order in plan:
        by_task.setdefault(task["id"], set()).add(order)
    assert all(len(orders) == 2 for orders in by_task.values())
    assert plan == e2e.triples(tasks, 2)


def test_replication_covers_positives_only_and_uses_what_the_judge_left(fake, monkeypatch):
    monkeypatch.setattr(e2e, "PHASES", (("primary", "haiku", 1, 0.05, False), ("replication", "sonnet", 1, 0.05, True)))
    base = ["--fixture-tasks", "pricing-page,neg-arithmetic", "--out-dir", str(fake / "out"), "--workers", "1", "--budget", "0.3",
            "--judge-reserve", "0.1", "--resume"]
    assert e2e.main([*base, "--phase", "primary"]) == 0  # --resume without earlier results is a first run
    results = saved(fake)
    assert len(results["runs"]) == 6
    assert [n["key"] for n in results["not_run"]] == [f"sonnet/pricing-page/r1/{a}" for a in "ABC"]
    judged = fake / "out" / e2e.JUDGE_CACHE
    judged.write_text(json.dumps({"k": {"charged_usd": 0.2}}))
    assert e2e.main([*base, "--phase", "replication"]) == 0
    assert {n["reason"] for n in saved(fake)["not_run"]} == {"budget"}
    judged.write_text(json.dumps({"k": {"charged_usd": 0.05}}))
    assert e2e.main([*base, "--phase", "replication"]) == 0
    results = saved(fake)
    assert results["not_run"] == [] and sum(r["model_alias"] == "sonnet" for r in results["runs"]) == 3


def test_infra_detection_ignores_normal_rate_events():
    ok = Stream(result={"subtype": "success", "result": "how a 429 rate limit works"})
    assert e2e.infra_failure(ok, "") is None
    budget = Stream(result={"subtype": "error_max_budget_usd", "is_error": True, "result": "rate limit"})
    assert e2e.infra_failure(budget, "") is None
    failed = Stream(result={"subtype": "success", "is_error": True, "result": "Invalid model"})
    assert e2e.infra_failure(failed, "") is None
    failed.rate_limits = [{"status": "rejected"}]
    assert e2e.infra_failure(failed, "")
    assert e2e.infra_failure(Stream(), "Error: ECONNRESET")


def test_arm_c_negative_does_not_need_a_posttooluse_event():
    def hook(event):
        return {"subtype": "hook_response", "hook_event": event}
    tools = {"tools": list(e2e.ALLOWED_TOOLS), "skills": []}
    stream = Stream(init=tools, result={"subtype": "success"}, hook_events=[hook("UserPromptSubmit"), hook("Stop")])
    args = ("C", ProcResult(0, False, 1), stream, {"x"}, e2e.HOOK_EVENTS["C"], [{}], None)
    assert e2e.classify(*args) == ("ok", "")
    stream.tool_uses = [{"id": "1", "name": "Write", "input": {}}]
    assert e2e.classify(*args)[0] == "invalid"


def test_environment_has_no_foreign_keys(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("SKILLGATE_THRESHOLD", "0.1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "keep")
    env = e2e.experiment_env()
    assert "GEMINI_API_KEY" not in env and env["ANTHROPIC_API_KEY"] == "keep"
    assert env["SKILLGATE_THRESHOLD"] != "0.1" and int(env["SLASH_COMMAND_TOOL_CHAR_BUDGET"]) == e2e.LISTING_CHARS


def test_real_runs_need_a_freeze_and_fixtures_stay_out(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(common, "verify_freeze", lambda: (_ for _ in ()).throw(common.FreezeError("no freeze")))
    assert e2e.main(["--dry-run"]) == 1
    assert e2e.main(["--fixture-tasks", "pricing-page", "--dry-run"]) == 1  # default folder is benchmarks/
    assert "no freeze" in capsys.readouterr().err


# --- evaluator 1 -------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    found = checks.Tools(tmp_path_factory.mktemp("tools"))
    found.probe()
    return found


@pytest.mark.parametrize("name, good, bad", [
    ("a.py", "x = 1\n", "def f(:\n"), ("a.json", "{}", "{,}"), ("a.yaml", "a: !Ref b\n", "a: [1\n"),
    ("a.toml", "a = 1\n", "a = \n"), ("a.html", "<!doctype html><ul><li>a<li>b</ul><svg><path d='x'/></svg>", "<div><b>x</div>"),
])
def test_offline_syntax(tools, name, good, bad):
    assert checks.syntax(name, good, tools)["state"] == "ok"
    assert checks.syntax(name, bad, tools)["state"] == "error"


@pytest.mark.parametrize("name, tool, good, bad", [
    ("a.tsx", "esbuild", "const a: number = <b>1</b>;", "const a = <b>;"), ("a.css", "esbuild-css", "a{color:red}", "a{color red}}"),
    ("a.html", "esbuild", "<p>x</p><script>let a = 1;</script>", "<p>x</p><script>let = = 1;</script>"),
    ("a.sql", "sqlglot", "SELECT 1;", "SELECT FROM (;"),
])
def test_external_syntax(tools, name, tool, good, bad):
    if tools.state[tool] != "available":
        pytest.skip(f"{tool} unavailable")
    assert checks.syntax(name, good, tools)["state"] == "ok"
    assert checks.syntax(name, bad, tools)["state"] == "error"


def test_missing_tools_are_never_a_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(checks.shutil, "which", lambda name: None)
    none = checks.Tools(tmp_path)
    assert set(none.probe().values()) == {"unavailable"}
    for name in ("a.tsx", "a.css", "a.sql", "a.rb"):
        assert checks.syntax(name, "x", none)["state"] == "not_checked"
    assert none.ruff({"a.py": "import os\n"}) is None
    task = {"gold": [], "tests": {"test_a.py": "def test_a(): pass"}, "requires": []}
    assert checks.run_tests(task, {}, checks.TestEnvs(tmp_path / "e"))["state"] == "not_checked"


def test_checks_compare_with_the_seed(tools):
    if tools.state["ruff"] != "available":
        pytest.skip("ruff unavailable")
    skills = {s.id: s for s in bench_arms.read_registry(common.REGISTRY)}
    task = {"gold": ["python-refactoring"], "seeds": {"m.py": "import os\n"}, "tests": {}, "expect_files": ["m.py", "n.py"]}
    checked = checks.check_run(task, {"files": {"m.py": "import os\nimport sys\n"}, "answer": ""}, skills, tools, None)
    assert [i["code"] for i in checked["ruff"]["items"] if i["code"] == "F401"] == ["F401"]
    assert next(i for i in checked["ruff"]["items"] if i["code"] == "F401")["count"] == 1
    assert checked["expected_missing"] == ["n.py"] and checked["tests"]["state"] == "not_applicable"
    assert checked["rules"]["state"] in ("scored", "not_covered")


def test_hidden_tests_outcomes(tmp_path, monkeypatch):
    """Runs with this interpreter, so nothing is downloaded."""
    monkeypatch.setattr(checks.TestEnvs, "_build", lambda self, key, wanted: (Path(sys.executable), ""))
    monkeypatch.setenv("GEMINI_API_KEY", "secret")
    envs = checks.TestEnvs(tmp_path)
    task = {"seeds": {"m.py": "def f(): return 1\n"}, "tests": {"test_m.py": (
        "import os\nfrom m import f\ndef test_a(): assert f() == 1\ndef test_b(): assert f() == 2\n"
        "def test_c(): assert 'GEMINI_API_KEY' not in os.environ\n")}}

    def go(files, timeout=60):
        r = checks.run_tests(task, files, envs, timeout=timeout)
        return r["state"], r["passed"], r["total"]

    assert go({}) == ("ran", 2, 3)
    assert go({"pytest.py": "1/0", "conftest.py": "1/0", "pytest.ini": "[pytest]\naddopts = --version"}) == ("ran", 2, 3)
    assert go({"m.py": "import missing_package"}) == ("collection_failed", 0, 3)
    assert go({"m.py": "import os; os._exit(0)"}) == ("crashed", 0, 3)
    assert go({"m.py": "while True: pass"}, timeout=4) == ("timeout", 0, 3)


def test_requirements_are_plain_names_only(tmp_path):
    envs = checks.TestEnvs(tmp_path)
    for bad in ("--index-url=http://x", "git+https://x/y", "./local", "a @ http://x"):
        assert envs.get([bad])[1] is None
    assert checks._REQUIREMENT.fullmatch("psycopg[binary]>=3.1,<4")
