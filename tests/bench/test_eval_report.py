"""The final report from made-up results files. Shapes come from the modules that write the real ones."""
import copy
import json
import re

import eval_common as common
import eval_judge as judge
import eval_report as report
import eval_routing as routing
import final_eval
import pytest

POS, NEG = [f"p{i}" for i in range(8)], [f"n{i}" for i in range(4)]
OK_CHECK = {"rules": {"state": "scored", "errors": 0, "warnings": 0, "items": []}, "syntax": {}, "syntax_errors": 0, "syntax_not_checked": 0,
            "ruff": {"state": "scored", "new": 0, "security": 0, "items": []}, "expected_missing": [],
            "tests": {"state": "ran", "passed": 2, "total": 2, "passed_ids": ["t::a", "t::b"], "failed_ids": []}}


def make_run(model, task, rep, arm, **extra):
    gold = ["skill-x"] if task in POS else []
    active = gold if arm != "A" else []
    return {"key": f"{model}/{task}/r{rep}/{arm}", "phase": "primary", "model_alias": model, "task": task, "rep": rep, "arm": arm,
            "gold": gold, "status": "ok", "status_detail": "", "wall_ms": 10_000 if arm == "A" else 20_000, "model": f"claude-{model}-9",
            "usage": {"output_tokens": 100, "total_input_tokens": 1000, "cost_usd": 0.01 if arm == "A" else 0.02},
            "activation": {"skills": active, "correct": bool(active) if gold else not active, "coverage": None,
                           "missed_gold": [g for g in gold if g not in active], "wrong_skills": []},
            "tokens": {"listing_est": 5000 if arm == "A" else 0, "injected_est": 0 if arm == "A" else 600, "feedback_est": 0},
            "stop_blocks": 0, "hook_failures": 0, **extra}


def make_routing():
    sizes, rows = (30, 300), []
    items = [("s1", "routing", "single", ["g1"], ["g1"]), ("s2", "routing", "single", ["g1"], ["bad"]), ("s3", "routing", "single", ["g1"], []),
             ("m1", "routing", "multi", ["g1", "g2"], ["g1"]), ("n1", "routing", "negative", [], ["bad"]), ("n2", "routing", "negative", [], [])]
    for size in sizes:
        for i, part, category, gold, chosen in items:
            for system in routing.SYSTEMS:
                row = {"set": part, "id": i, "category": category, "gold": gold, "lures": [], "size": size, "system": system,
                       "ranking": [*chosen, "g1", "zz"]}
                if system == "skillgate":
                    row["selected"] = chosen
                rows.append({**row, **routing.judge_row(row)})
    origins = {"bad": "registry distractor", "g1": "registry skill", "zz": "synthetic same_tech"}
    metrics = {s: {str(n): routing.metrics([r for r in rows if r["system"] == s and r["size"] == n], origins, 200) for n in sizes}
               for s in routing.SYSTEMS}
    spread = {"n": 60, "p50": 12.5, "p95": 30.0, "min": 1, "max": 40, "failures": {}}
    return {"sets": {"routing": {"metrics": metrics, "slopes": routing.slope_table(rows, 200)}}, "rows": rows, "official": True,
            "created_at": "now", "seed": common.SEED, "python": "3", "freeze": {"suite_sha256": "suite"},
            "latency": {"platform": "P", "cpu_count": 8, "sizes": {"30": {"in_process_warm": spread, "hook_fresh_process": {**spread, "p50": 600.0},
                                                                             "hook_via_daemon": "not available"}}}}


@pytest.fixture
def data(tmp_path):
    runs = [make_run("haiku", t, r, a) for t in POS + NEG for r in (1, 2) for a in "ABC"]
    runs += [make_run("sonnet", t, 1, a) for t in POS[:2] for a in "ABC"]
    by = {r["key"]: r for r in runs}
    by["haiku/p0/r1/C"] |= {"status": "timeout", "status_detail": r"killed in C:\Users\jane\x", "usage": None}
    by["haiku/n0/r1/C"]["activation"] |= {"skills": ["skill-x"], "correct": False, "wrong_skills": ["skill-x"]}
    checks = {r["key"]: copy.deepcopy(OK_CHECK) for r in runs if r["status"] == "ok"}
    for key, c in checks.items():
        if "/n" in key:
            c |= {"rules": {"state": "not_applicable"}, "ruff": {"state": "not_applicable"}, "tests": {"state": "not_applicable"}}
        elif key.endswith("/A"):
            c["rules"] = {"state": "scored", "errors": 2, "warnings": 1, "items": []}
    checks["haiku/p1/r1/C"]["tests"] |= {"passed": 1, "passed_ids": ["t::a"], "failed_ids": ["t::b"], "missing_modules": ["argon2"]}
    pairs = []
    for r in runs:
        if r["arm"] != "C":
            continue
        base = {"pair": r["key"][:-2], "model": r["model_alias"], "task": r["task"], "rep": r["rep"], "group": "positive" if r["gold"] else "negative"}
        if r["status"] != "ok":
            pairs.append({**base, "state": "no_pair", "detail": "A ok, C timeout"})
            continue
        outcome = {"p2": "A", "p3": "tie"}.get(r["task"], "C" if r["gold"] else "tie")
        order = {"overall": outcome, "reason": "because", "overall_position": "X" if outcome != "tie" else "tie"}
        pairs.append({**base, "state": "judged", "outcome": outcome, "agreed": True, "flipped": False, "orders": [order, order],
                      "criteria": dict.fromkeys(judge.CRITERIA, outcome)})
    phases = [{"phase": "primary", "model": "haiku", "runs": 2}, {"phase": "replication", "model": "sonnet", "runs": 1}]
    phases[1]["positives_only"] = True
    planned = [f"sonnet/{t}/r1/{a}" for t in POS[2:] for a in "ABC"]

    def role(model, rows, **extra):
        return {"meta": {"provider": "claude" if model == "sonnet" else "gemini", "model": model, "model_versions": [f"{model}-001"], "settings": {},
                         "seed": 1, "price_known": True, "price_source": "u", "list_price_usd": 0.4, "charged_usd": 0.4, "billing": "paid",
                         "calls_used": 9, "tokens_in": 1, "tokens_out": 1, "redactions": {"A": {}, "C": {"skill phrase": 3}}},
                "controls": None, "pairs": rows, "summary": judge.summarize(rows), **extra}
    primary = [p for p in pairs if p["model"] == "haiku"]
    crosscheck = copy.deepcopy([p for p in primary if p["rep"] == 1 and p["group"] == "positive"][:4])  # the quota ran out
    crosscheck[1]["outcome"] = "tie"  # p1; the headline says C
    roles = {"headline": role("sonnet", primary, controls={"identical_is_tie": {"passed": True, "state": "judged"},
                                                           "broken_loses": {"passed": False, "state": "judged"}}),
             "crosscheck": role("gemini-4-hydrogen", crosscheck), "replication": role("sonnet", [p for p in pairs if p["model"] == "sonnet"])}
    files = {
        "e2e": {"meta": {"fixture": False, "suite_sha256": "suite", "phases": phases, "effort": "medium", "seed": 1, "timeout_s": 120, "workers": 3,
                         "claude_version": "9.9", "platform": "Windows", "started_at": "s", "finished_at": "f", "listing_char_budget": 60000,
                         "tasks": [{"id": t, "prompt": f"please do | {t}", "gold": ["skill-x"] if t in POS else [], "kind": "build"} for t in POS + NEG]},
                "runs": runs, "infra_log": [], "not_run": [{"key": k, "reason": "budget"} for k in planned],
                "spend": {"runs_usd": 1.5, "limit_usd": 5.0}},
        "checks": {"meta": {"tools": {"ruff": "available", "esbuild": "unavailable"}, "versions": {"ruff": "ruff@1"}},
                   "environments": {"httpx": ["httpx==1"]}, "runs": checks},
        "judge": {"fixture": False, "roles": roles, "agreement": judge.agreement(roles["headline"], roles["crosscheck"])},
        "routing": make_routing(),
        "misfires": [{"prompt_summary": "a status report", "selected": "cli-tool-design", "expected": "none"}],
        "suite": {"provenance": {"author_model": ["author-1"], "labeller_model": "labeller-1", "label_agreement": "121/130",
                                 "reworded_for_overlap": ["x001", "x002"], "fixture_checks": {
                                     "e01": {"reference": "4/4", "untouched": "1/4"}, "e02": {"reference": "5/5", "untouched": "4/5"}}},
                  "routing": [{"id": i, "prompt": f"prompt {i}"} for i in ("s1", "s2", "s3", "m1", "n1", "n2")]},
        "freeze": {"git": {"system_commit": "aaa", "suite_commit": "bbb"}, "suite_sha256": "suite", "created_at": "c",
                   "trees": {"src": {"sha256": "ccc"}}, "router_config": {"threshold": 0.5}, "library_generator_as_frozen": False,
                   "harness_files": {"eval_report.py": "old", "eval_common.py": common.sha256_file(common.BENCH / "eval_common.py")}},
        "deviations": ["Something was changed."],
    }
    for name, content in files.items():
        (tmp_path / report.FILES[name]).write_text(json.dumps(content), encoding="utf-8")
    return tmp_path


def text_of(folder):
    report.write(folder)
    return (folder / report.REPORT_NAME).read_text(encoding="utf-8")


def part(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


def test_summary_has_one_table_per_model_and_marks_the_incomplete_one(data):
    text = text_of(data)
    summary = part(text, "## 1.", "## 2.")
    haiku, sonnet = summary.split("### Replication: sonnet")
    assert summary.count("| Metric | A: vanilla") == 2
    assert "INCOMPLETE" not in haiku and "**INCOMPLETE:** 18 of 24 runs were never made" in sonnet
    assert "| Activation recall | 0% (0/16;" in haiku and "100% (16/16;" in haiku  # the timed-out run did activate
    assert re.search(r"False positive rate \| 0% \(0/8;.*12% \(1/8;", haiku)
    assert "| SkillGate rule errors, new | 32 in 16 runs | 0 in 16 runs | 0 in 15 runs |" in haiku
    assert "32/32 (100%) in 16 runs | 32/32 (100%) in 16 runs | 29/30 (97%) in 15 runs" in haiku
    assert "| Runs whose code needs a package the tests lack | 0 | 0 | 1 (argon2) |" in haiku
    assert "15 ok" not in haiku and "23 ok, 1 timeout" in haiku
    assert "12.5 / 30.0 ms; as a hook process 600 / 30 ms" in haiku


def test_losses_are_listed_next_to_wins(data):
    haiku = part(text_of(data), "#### haiku: what the paired", "### Replication")
    better, worse = part(haiku, "did better**", "**SkillGate (C) did worse"), part(haiku, "did worse**", "**Not supported")
    assert "Gold skill active" in better and "SkillGate rule errors" in better
    assert "Cost per run (USD): +0.0100" in worse and "timeouts at the deadline: +10.0" in worse
    assert "Any skill active (negatives)" in part(haiku, "Fewer than 6 prompts", "**No difference")
    assert "Blind judge" in haiku
    # The timed-out run has no cost, violations or tests, but it still counts against C.
    assert "Runs completed: -4 pts [-12 pts, +0 pts]" in part(haiku, "Not supported either way", "**Fewer")


def test_two_prompts_never_support_a_claim(data):
    sonnet = part(text_of(data), "#### sonnet: what the paired", "Rates come with")
    assert part(sonnet, "did better**", "**").strip() == "- none" and part(sonnet, "did worse**", "**").strip() == "- none"


def test_failure_analysis_follows_the_rules(data):
    failures = part(text_of(data), "## 6.", "## 7.")
    assert "Routing misses (no skill selected): 1" in failures and "`s3`" in failures and "prompt s3" in failures
    assert "Hijacks (a wrong skill selected first): 1" in failures and "False positives: 1" in failures
    assert "Partial multi-skill selections: 1" in failures
    assert "Judged pairs that SkillGate (C) lost: 2" in failures  # p2, twice on haiku; sonnet ran p0 and p1 only
    assert "Judged pairs that tied: 10" in failures  # p3 twice and all eight negative pairs
    assert "`haiku/p1/r1/C` (ran): t::b" in failures
    assert "`haiku/p0/r1/C`: timeout" in failures and "Never started (budget)" in failures
    assert "`haiku/n1`: 10.0 s to 20.0 s" in failures  # a negative that only got slower
    assert "`haiku/p4`" not in part(failures, "Prompts where C cost more", "#### Functional")


def test_no_private_paths_and_everything_reproducible(data):
    text = text_of(data)
    assert "jane" not in text and not re.search(r"[A-Za-z]:\\Users|/home/", text)
    for needed in ("`aaa`", "`bbb`", "claude-haiku-9", "sonnet-001", "9.9", str(common.SEED), report.COMMAND, "Something was changed.",
                   "2603.22455", "2602.12670", "2605.16508", "FC@10", "httpx==1", "esbuild", "FAILED"):
        assert needed in text, needed
    assert "please do \\| p2" in text


def test_judges_are_reported_separately(data):
    text = text_of(data)
    assert re.search(r"Headline judge \(Claude Sonnet\) win rate, A against C \| 13%.*15 pairs", text)
    assert "3 of 4 pairs" in part(text, "Cross-check judge (Gemini) win rate", "\n")
    section = part(text, "## 5.", "## 6.")
    assert "same outcome on 2 of 3 pairs (67%) and opposite winners on 0" in section and "| C won | tie |" in section
    assert "Headline: `sonnet`" in section and "Cross-check: `gemini-4-hydrogen`" in section and "Replication: `sonnet`" in section
    assert "broken loses: FAILED" in section and "Position bias" in section


def test_provenance_misfires_and_generator_deviation(data):
    text = text_of(data)
    made = part(text, "## 7.", "## 8.")
    for needed in ("author-1", "labeller-1", "121/130", "2 (x001, x002)", "| e02 | 5/5 | 4/5 |"):
        assert needed in made, needed
    assert "say little about the agent's work: e02 (4/5)." in made
    assert "| a status report | cli-tool-design | none |" in part(text, "### Misfires observed", "## 7.")
    deviations = part(text, "## 9.", "## 10.")
    assert "generator of the synthetic distractor" in deviations
    assert "differ from the freeze" in deviations and "`eval_report.py`" in deviations and "eval_common" not in deviations


def test_missing_files_say_not_run(tmp_path):
    text = text_of(tmp_path)
    assert "Eval A was not run" in text and "Eval B was not run" in text and "None recorded." in text
    assert "not run" in part(text, "## 6.", "## 7.")


def test_mixed_results_are_refused(data):
    e2e = json.loads((data / report.FILES["e2e"]).read_text())
    e2e["meta"]["suite_sha256"] = "other"
    (data / report.FILES["e2e"]).write_text(json.dumps(e2e))
    with pytest.raises(ValueError, match="another suite"):
        report.load(data)


def test_fixture_results_carry_a_banner(data):
    e2e = json.loads((data / report.FILES["e2e"]).read_text())
    e2e["meta"]["fixture"] = True
    (data / report.FILES["e2e"]).write_text(json.dumps(e2e))
    assert "FIXTURE DATA" in text_of(data)


def test_scrub():
    assert report.scrub(r"C:\Users\Jo Doe".replace(" Doe", "") + r"\a and /home/jo/b and c:/users/jo/c") == r"~\a and ~/b and ~/c"
    assert report.scrub("see /homepage/x and docs/home/y") == "see /homepage/x and docs/home/y"


# --- final_eval.py -----------------------------------------------------------------------------

def launched(monkeypatch, argv, *, codes=None, freeze=lambda: {}):
    ran = []
    monkeypatch.setattr(common, "verify_freeze", freeze)
    monkeypatch.setattr(final_eval.eval_report, "main", lambda argv: ran.append("report") or 0)
    monkeypatch.setattr(final_eval, "run_step", lambda command, timeout: ran.append(
        " ".join([re.split(r"[\\/]", command[0])[-1], *command[1:]])) or (codes or {}).get(ran[-1].split()[0], 0))
    return final_eval.main(argv), ran


def test_single_command_order_and_modes(monkeypatch, tmp_path):
    monkeypatch.setattr(common, "BENCH", tmp_path)
    (tmp_path / report.FILES["e2e"]).write_text("{}")
    code, ran = launched(monkeypatch, [])
    assert code == 0 and [r.split()[0] for r in ran[:3]] == ["eval_library.py", "eval_routing.py", "eval_routing.py"]
    short = [r.split()[0] + " " + r.split()[-1] for r in ran[3:-1]]
    assert short == ["eval_e2e.py primary", "eval_checks.py eval_checks.py", "eval_judge.py headline", "eval_judge.py crosscheck",
                     "eval_e2e.py replication", "eval_checks.py eval_checks.py", "eval_judge.py replication"]
    code, ran = launched(monkeypatch, ["--skip-live"])
    assert not any(r.startswith(("eval_e2e", "eval_judge")) for r in ran)
    assert launched(monkeypatch, ["--report-only"]) == (0, ["report"])
    code, ran = launched(monkeypatch, ["--dry-run"])
    assert all(r.endswith("--dry-run") for r in ran)


def test_single_command_keeps_the_order_after_a_stop(monkeypatch, tmp_path):
    def broken():
        raise common.FreezeError("changed")
    assert launched(monkeypatch, [], freeze=broken) == (1, [])
    monkeypatch.setattr(common, "BENCH", tmp_path)
    (tmp_path / report.FILES["e2e"]).write_text("{}")
    code, ran = launched(monkeypatch, [], codes={"eval_e2e.py": 3})
    assert code == 1 and not any("replication" in r or "headline" in r for r in ran) and ran[-1] == "report"
    code, ran = launched(monkeypatch, [], codes={"eval_judge.py": 2})  # unusable replies: one retry, then go on
    assert code == 1 and sum("headline" in r for r in ran) == 2 and any(r.endswith("--phase replication") for r in ran)
