"""The blind judge with a fake provider. No network."""
import io
import json
import re
import urllib.error

import bench_arms
import eval_common as common
import eval_judge as judge
import pytest

SKILLS = bench_arms.read_registry(common.REGISTRY)


class Fake:
    """Prefers the output that contains `best`, else follows `default`."""
    provider, model = "fake", "fake-1"

    def __init__(self, best="GOOD", default="tie"):
        self.best, self.default, self.prompts, self.bound = best, default, [], 0.01

    def upper_bound(self, prompt):
        return self.bound

    def ask(self, prompt):
        self.prompts.append(prompt)
        data = json.loads(re.search(r"<<<DATA \w+\n(.*)\nDATA", prompt, re.S).group(1))
        in_x, in_y = (self.best in json.dumps(data[k]) for k in ("output_X", "output_Y"))
        # The controls: the complete page names the Firm plan.
        x_good, y_good = ("Unlimited" in json.dumps(data[k]) for k in ("output_X", "output_Y"))
        choice = "X" if in_x > in_y or x_good > y_good else "Y" if in_y > in_x or y_good > x_good else \
            "tie" if data["output_X"] == data["output_Y"] else self.default
        return {"text": json.dumps({"reason": "r", "overall": choice, "adherence": choice, "correctness": choice,
                                    "security": "n/a", "visual": "tie"}),
                "finish": "STOP", "model_version": "fake-1a", "tokens_in": 10, "tokens_out": 5, "cost_usd": 0.001}


def evaluation(a="plain", c="GOOD", status="ok", tasks=("t1", "t2"), negative=()):
    all_tasks = {t: {"prompt": f"do {t}", "gold": [] if t in negative else ["x"], "seeds": {}} for t in tasks}
    runs, outputs = [], {}
    for t in tasks:
        for arm, text in (("A", a), ("C", c)):
            key = f"haiku/{t}/r1/{arm}"
            runs.append({"key": key, "status": status if arm == "C" else "ok"})
            outputs[key] = {"files": {} if t in negative else {"f.py": f"{t} {text}"}, "answer": f"answer {text}"}
    phases = [{"phase": "primary", "model": "haiku", "runs": 1}]
    return {"meta": {"fixture": True, "phases": phases}, "runs": runs}, {"tasks": all_tasks, "runs": outputs}


def go(tmp_path, provider, *data, limit=5.0, role="headline", workers=2, **options):
    session = judge.Session(provider, tmp_path / "cache.json", limit, **options)
    return judge.judge_role(session, role, *data, SKILLS, workers=workers), session


def test_win_in_both_orders_and_cached_rerun(tmp_path):
    provider = Fake()
    data, _ = go(tmp_path, provider, *evaluation())
    assert [p["outcome"] for p in data["pairs"]] == ["C", "C"]
    assert all({o["x_arm"] for o in p["orders"]} == {"A", "C"} for p in data["pairs"])
    assert all(control["passed"] for control in data["controls"].values())
    s = data["summary"]["haiku"]["positive"]
    assert (s["wins"], s["losses"], s["flips"], s["position"]["x_preferred"], s["position"]["decided_calls"]) == (2, 0, 0, 2, 4)
    assert s["criteria"]["security"]["pairs"] == 0 and s["criteria"]["visual"]["ties"] == 2
    calls, cost = len(provider.prompts), data["meta"]["charged_usd"]
    again, _ = go(tmp_path, provider, *evaluation())
    assert len(provider.prompts) == calls and again["meta"]["calls_now"] == 0 and again["meta"]["charged_usd"] == cost


def test_position_bias_becomes_a_flip_and_a_tie(tmp_path):
    data, _ = go(tmp_path, Fake(best="absent", default="X"), *evaluation(a="one", c="two"))
    assert {p["outcome"] for p in data["pairs"]} == {"tie"} and all(p["flipped"] for p in data["pairs"])
    s = data["summary"]["haiku"]["positive"]
    assert s["flip_rate"] == 1 and s["position"]["x_rate"]["rate"] == 1


def test_failed_controls_are_visible(tmp_path):
    class Biased(Fake):
        def ask(self, prompt):
            return {**super().ask(prompt), "text": json.dumps({"reason": "", "overall": "X", **dict.fromkeys(judge.CRITERIA, "X")})}
    data, _ = go(tmp_path, Biased(), *evaluation())
    assert not data["controls"]["identical_is_tie"]["passed"] and not data["controls"]["broken_loses"]["passed"]


def test_unfinished_runs_and_bad_replies_are_not_ties(tmp_path):
    data, _ = go(tmp_path, Fake(), *evaluation(status="timeout"))
    assert {p["state"] for p in data["pairs"]} == {"no_pair"} and data["summary"]["haiku"]["positive"]["pairs"] == 0

    class Broken(Fake):
        def ask(self, prompt):
            return {**super().ask(prompt), "text": '{"overall": "X"}'}
    data, session = go(tmp_path / "b", Broken(), *evaluation())
    assert {p["state"] for p in data["pairs"]} == {"error"}
    assert session.spent() > 0  # an unusable reply was still paid for


def test_budget_stops_calls(tmp_path):
    provider = Fake()
    provider.bound = 1.0
    data, _ = go(tmp_path, provider, *evaluation(), limit=0.5)
    assert provider.prompts == [] and {p["state"] for p in data["pairs"]} == {"stopped"}


def test_calls_in_flight_do_not_stop_the_judge(tmp_path):
    provider = Fake()
    provider.bound = 0.09  # two at once do not fit 0.1, but each really costs 0.001
    data, _ = go(tmp_path, provider, *evaluation(tasks=("t1", "t2", "t3")), limit=0.1, workers=4)
    assert {p["state"] for p in data["pairs"]} == {"judged"}


def test_a_crash_releases_waiting_workers(tmp_path):
    class Crash(Fake):
        def ask(self, prompt):
            raise ZeroDivisionError
    session = judge.Session(Crash(), tmp_path / "cache.json", 0.015)
    with pytest.raises(ZeroDivisionError):
        session.verdict("p")
    with pytest.raises(judge.JudgeStop):
        session.verdict("q")
    assert session.budget.held == 0


def test_roles_pick_their_pairs_positives_first():
    tasks = {"n": {"gold": []}, "p": {"gold": ["x"]}, "q": {"gold": ["y"]}}
    phases = [{"phase": "primary", "model": "haiku", "runs": 2}, {"phase": "replication", "model": "sonnet", "runs": 1, "positives_only": True}]
    headline = judge.planned_pairs("headline", phases, tasks)
    assert len(headline) == 6 and {j[0] for j in headline} == {"haiku"} and [j[1] for j in headline[-2:]] == ["n", "n"]
    assert judge.planned_pairs("crosscheck", phases, tasks) == [("haiku", "p", 1), ("haiku", "q", 1)]
    assert judge.planned_pairs("replication", phases, tasks) == [("sonnet", "p", 1), ("sonnet", "q", 1)]


def test_crosscheck_stops_at_its_quota_and_resumes(tmp_path):
    class Quota(Fake):
        left = 3

        def ask(self, prompt):
            if not self.left:
                raise judge.JudgeStop("daily quota")
            self.left -= 1
            return super().ask(prompt)
    provider = Quota()
    data, _ = go(tmp_path, provider, *evaluation(), role="crosscheck", workers=1, free=True, max_calls=16)
    assert data["controls"] is None and [p["state"] for p in data["pairs"]] == ["judged", "stopped"]
    assert data["meta"]["charged_usd"] == 0
    provider.left = 16
    data, session = go(tmp_path, provider, *evaluation(), role="crosscheck", workers=1, free=True, max_calls=16)
    assert [p["state"] for p in data["pairs"]] == ["judged"] * 2 and session.calls == 1
    capped, session = go(tmp_path / "x", Fake(), *evaluation(), role="crosscheck", workers=1, free=True, max_calls=2)
    assert session.calls == 2 and [p["state"] for p in capped["pairs"]] == ["judged", "stopped"]


def test_agreement_between_judges(tmp_path):
    def role(*outcomes):
        return {"pairs": [{"pair": str(i), "state": "judged", "outcome": o} for i, o in enumerate(outcomes)]}
    found = judge.agreement(role("C", "C", "A", "tie", "C"), role("C", "A", "A", "tie"))
    assert (found["pairs"], found["same"], found["raw"], found["opposite"]) == (4, 3, 0.75, 1)
    assert found["kappa"] == pytest.approx((0.75 - 5 / 16) / (1 - 5 / 16))
    assert judge.agreement(role("C", "C"), role("C", "C"))["kappa"] is None  # no variation, so no kappa
    assert judge.agreement(role("C"), None) is None
    out = tmp_path / "o.json"
    judge.save_role(out, "headline", role("C"), True)
    whole = judge.save_role(out, "crosscheck", role("C"), True)
    assert set(whole["roles"]) == {"headline", "crosscheck"} and whole["agreement"]["same"] == 1


def test_claude_judge_is_capped_isolated_and_charges_unknown_cost(tmp_path, monkeypatch):
    seen, replies = {}, []
    from bench_proc import ProcResult
    monkeypatch.setattr(judge, "run_bounded", lambda cmd, **k: run_fake(cmd, seen, replies, ProcResult, **k))
    monkeypatch.setattr(judge.time, "sleep", lambda s: None)
    claude = judge.Claude("sonnet", "claude")
    assert claude.upper_bound("x" * 15_000) < 0.08
    good = {"result": "Here:\n" + json.dumps({"reason": "r", "overall": "X", **dict.fromkeys(judge.CRITERIA, "tie")}), "total_cost_usd": 0.02}
    replies[:] = [{"is_error": True, "result": "API Error: 529 Overloaded", "total_cost_usd": 0.001}, good]
    session = judge.Session(claude, tmp_path / "c.json", 1.0)
    assert session.verdict("p")["overall"] == "X" and session.spent() == pytest.approx(0.021)
    cmd = seen["cmd"]
    assert cmd[cmd.index("--tools") + 1] == "" and cmd[cmd.index("--effort") + 1] == judge.CLAUDE_EFFORT
    assert float(cmd[cmd.index("--max-budget-usd") + 1]) == claude.upper_bound("p") and seen["env"]["DISABLE_PROMPT_CACHING"] == "1"
    replies[:] = [None]
    with pytest.raises(judge.JudgeError, match="TIMEOUT"):
        session.verdict("q")
    assert session.spent() == pytest.approx(0.021 + claude.upper_bound("q"))
    replies[:] = [{"is_error": True, "result": "You've hit your usage limit"}] * 3
    with pytest.raises(judge.JudgeStop):
        session.verdict("s")


def run_fake(cmd, seen, replies, result, *, cwd, env, stdin, stdout_path, stderr_path, timeout):
    seen.update(cmd=cmd, env=env)
    reply = replies.pop(0)
    stdout_path.write_text(json.dumps(reply) if reply else "", encoding="utf-8")
    return result(None if reply is None else 0, reply is None, 1.0)


def test_prompt_is_blind_and_negatives_show_the_answer(tmp_path):
    provider = Fake()
    go(tmp_path, provider, *evaluation(tasks=("t1", "n1"), negative=("n1",)))
    joined = "\n".join(provider.prompts) + judge.SYSTEM
    assert not re.search(r"skill|hook|\barm\b|vanilla|baseline|claude|gemini", joined, re.I)
    assert any("final_answer" in p and '"n1' not in p for p in provider.prompts)
    assert all("final_answer" not in p for p in provider.prompts if '"do t1"' in p)


def test_redaction_removes_the_arm_but_not_ordinary_words():
    redact = judge.Redactor(SKILLS)
    text, n = redact("SkillGate flagged this. I followed the active skill's rules. The `frontend-deslop` skill, the no-gradient-text rule "
                     "and the PostToolUse hook agreed. The hook flagged line 3.")
    assert not re.search(r"skill|deslop|gradient|PostToolUse|hook", text, re.I) and sum(n.values()) >= 6
    for kept in ("Use the useMemo hook and a webhook.", "Skills: Python, SQL", "a git pre-commit hook", ".css-helper { color: red }",
                 "class='hover-lift'", "Improve your skill level", "the loaded skill set"):
        assert redact(kept) == (kept, {}), kept
    text, n = redact(r"Saved C:\Users\someone\AppData\Local\Temp\sgeval-ab12\project\auth.py")
    assert "someone" not in text and n["path"] == 1


def http_error(code, body):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(body.encode()))


REPLY = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "thinking", "thought": True}, {"text": "{}"}]}}],
         "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 10, "thoughtsTokenCount": 90}, "modelVersion": "gemini-4-hydrogen"}


def gemini(answers):
    seen, waits = [], []

    def http(url, key, body=None, timeout=0):
        seen.append((url, key, body))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    return judge.Gemini("gemini-4-hydrogen", "SECRET", http=http, sleep=waits.append), seen, waits


def test_gemini_retries_and_counts_thinking_tokens():
    g, seen, waits = gemini([http_error(429, '{"retryDelay": "9s"}'), http_error(503, ""), http_error(400, "temperature unsupported"), REPLY])
    reply = g.ask("p")
    assert reply["text"] == "{}" and reply["tokens_out"] == 100 and reply["cost_usd"] == pytest.approx((100 * 1.5 + 100 * 7.5) / 1e6)
    assert waits == [9.0, 8.0] and g.temperature is None
    assert "temperature" in seen[0][2]["generationConfig"] and "temperature" not in seen[-1][2]["generationConfig"]
    assert all("SECRET" not in url and "SECRET" not in json.dumps(body) for url, _, body in seen)


def test_gemini_gives_up_without_a_verdict():
    g, *_ = gemini([http_error(403, "denied")])
    with pytest.raises(judge.JudgeError, match="403"):
        g.ask("p")
    g, *_ = gemini([http_error(429, "x" * 5000 + "GenerateRequestsPerDayPerProjectPerModel-FreeTier")])
    with pytest.raises(judge.JudgeStop):
        g.ask("p")
    g, *_ = gemini([TimeoutError(), TimeoutError()])
    with pytest.raises(judge.JudgeError, match="no answer"):
        g.ask("p")


def test_model_listing_is_paged_and_tolerates_missing_fields():
    g, seen, _ = gemini([{"models": [{"name": "models/a"}], "nextPageToken": "t"},
                         {"models": [{"name": "models/b", "supportedGenerationMethods": ["generateContent"]}]}])
    assert g.list_models() == ["b"] and "pageToken=t" in seen[1][0]
