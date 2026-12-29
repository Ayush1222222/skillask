"""End-to-end runs against a fake claude, with registry and hooks stubbed. No model calls."""
import json
import sys
import types
from pathlib import Path

import pytest

import bench_arms
import bench_report
import run_ab
from bench_tasks import TASKS

FAKE_CLAUDE = '''
import json, os, pathlib, sys
prompt = sys.stdin.buffer.read().decode("utf-8")
skills = [p.name for p in pathlib.Path(".claude/skills").glob("*")]
arm_b = pathlib.Path(".claude/arm_b").exists()
emit = lambda e: print(json.dumps(e))
emit({"type": "system", "subtype": "init", "model": "fake-model", "session_id": "s1", "skills": skills,
      "tools": ["Skill", "Read", "Write", "Edit", "Glob", "Grep"]})
if arm_b:
    emit({"type": "system", "subtype": "hook_response", "hook_event": "UserPromptSubmit", "stdout": ""})
    if not os.environ.get("FAKE_ROUTER_CRASH"):
        logs = pathlib.Path(os.environ["SKILLGATE_LOG_DIR"])
        logs.mkdir(parents=True, exist_ok=True)
        (logs / "routes.jsonl").write_text(json.dumps({"session_id": "s1", "selected_skills": []}))
if "pricing" in prompt:
    pathlib.Path("pricing.html").write_text("ok\\n" if arm_b else "BAD\\nBAD\\n")
emit({"type": "result", "subtype": "success", "is_error": False, "result": "done", "num_turns": 1,
      "total_cost_usd": 0.01, "usage": {"input_tokens": 100 if arm_b else 50, "output_tokens": 5}})
'''


@pytest.fixture
def stubbed(tmp_path, monkeypatch):
    expected = [t.expected_skill for t in TASKS if t.positive]
    names = expected + [f"filler-{i}" for i in range(30 - len(expected))]
    registry = tmp_path / "registry"
    registry.mkdir()
    for name in names:
        (registry / f"{name}.md").write_text(
            f"---\nid: {name}\nname: {name}\ndescription: d\nverification_rules:\n"
            f"  - {{id: no-bad, files: ['*.html'], severity: error}}\n---\nBody of {name}, long enough to match.\n",
            encoding="utf-8")
    monkeypatch.setenv("SKILLGATE_REGISTRY", str(registry))
    script = tmp_path / "fake_claude.py"
    script.write_text(FAKE_CLAUDE, encoding="utf-8")

    verifier = types.ModuleType("skillgate.verifier")
    verifier.check_file = lambda path, rules, content=None: [
        types.SimpleNamespace(line=i, rule_id="no-bad", severity="error")
        for i, line in enumerate(content.splitlines(), 1) if "BAD" in line]
    monkeypatch.setitem(sys.modules, "skillgate.verifier", verifier)

    def install_b(ws, env, python=None):
        (ws / ".claude").mkdir(parents=True)
        (ws / ".claude" / "arm_b").write_text("")

    monkeypatch.setattr(bench_arms, "install_arm_b", install_b)
    monkeypatch.setattr(run_ab, "find_claude", lambda: sys.executable)
    monkeypatch.setattr(run_ab, "claude_command", lambda exe, **kw: [sys.executable, str(script)])
    return tmp_path


def run(stubbed, *extra):
    return run_ab.main(["--out-dir", str(stubbed / "out"), "--skip-latency", *extra])


def test_full_run_publishes_and_rerenders(stubbed, capsys):
    assert run(stubbed) == 0
    out = stubbed / "out"
    results = json.loads((out / "results.json").read_text(encoding="utf-8"))
    assert [(r["task"], r["arm"], r["status"]) for r in results["runs"]] == [
        (t.id, a, "ok") for t in TASKS[:3] for a in "AB"]
    summary = bench_report.summarize(results)
    # Only the pricing task wrote a file, so one pair is scored; the other is no_output, not zero violations.
    assert (summary["errors"]["n"], summary["errors"]["a_mean"], summary["errors"]["b_mean"]) == (1, 2, 0)
    assert summary["arms"]["A"]["scoring_states"] == {"scored": 1, "no_output": 1}
    report = (out / "PROOF_REPORT.md").read_text(encoding="utf-8")
    assert "Input tokens per run" in report.split("**Where the vanilla arm did better:**")[1].splitlines()[0]
    assert "Not enough to conclude" in report and "Limitations" in report
    assert str(Path.home()) not in report + json.dumps(results)
    (out / "PROOF_REPORT.md").unlink()
    assert run(stubbed, "--report-only") == 0
    assert (out / "PROOF_REPORT.md").read_text(encoding="utf-8") == report
    assert "Arm A" in capsys.readouterr().out


def test_crashed_router_is_not_a_clean_negative(stubbed, monkeypatch):
    monkeypatch.setenv("FAKE_ROUTER_CRASH", "1")
    assert run(stubbed, "--task", "neg-arithmetic") == 0
    results = json.loads((stubbed / "out" / "results.json").read_text(encoding="utf-8"))
    assert [r["status"] for r in results["runs"]] == ["ok", "error"]
    assert bench_report.summarize(results)["arms"]["B"]["activation"]["negative_runs"] == 0


def test_dry_run_and_single_arm_never_publish(stubbed):
    assert run(stubbed, "--dry-run", "--all") == 0
    assert not (stubbed / "out").exists()
    assert run(stubbed, "--arm", "A", "--task", "pricing-page") == 0
    assert not (stubbed / "out" / "results.json").exists()


def test_failed_preflight_stops_a_live_run(stubbed, capsys):
    next((stubbed / "registry").glob("filler-*.md")).unlink()
    assert run(stubbed) == 1
    assert "29 skills" in capsys.readouterr().err
    assert not (stubbed / "out").exists()


def test_harness_failure_is_an_error_record(stubbed, monkeypatch):
    monkeypatch.setattr(bench_arms, "install_arm_a", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    assert run(stubbed, "--task", "pricing-page") == 0
    results = json.loads((stubbed / "out" / "results.json").read_text(encoding="utf-8"))
    assert [r["status"] for r in results["runs"]] == ["error", "ok"]
    assert bench_report.summarize(results)["errors"]["n"] == 0


@pytest.mark.parametrize("argv", [["--timeout", "121"], ["--limit", "9"], ["--task", "x"], ["--latency-runs", "5"]])
def test_bad_arguments_are_rejected(argv):
    with pytest.raises(SystemExit):
        run_ab.parse_args(argv)


def test_pair_order_alternates():
    assert [run_ab.pair_order(i, "both") for i in range(3)] == ["AB", "BA", "AB"]


def test_sign_test():
    assert bench_report.sign_test(0, 0) is None
    assert bench_report.sign_test(5, 0) == 0.0625
    assert bench_report.sign_test(6, 0) < 0.05
    assert bench_report.sign_test(1, 1) == 1.0
