from __future__ import annotations

import json
from pathlib import Path

import pytest

from brain_fakes import Fake, good
from skillask import brain, gate as gates, github_skills, must_ask, providers

SITE = "Build me a website for my bakery with an order form. Only I will read the orders."
SLOW = "Our monthly sales report query takes 45 seconds in Postgres, can you speed it up?"
FOUND = [{"key": "github-1", "name": "pg-fast", "about": "Fast queries.", "repo": "a/b", "url": "https://github.com/a/b", "stars": 5,
          "licence": "MIT", "removed": 1, "text": "SECRET SKILL TEXT"}]


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setenv("SKILLASK_LOG_DIR", str(tmp_path))
    monkeypatch.setenv("SKILLASK_REGISTRY", str(Path(__file__).parents[2] / "registry" / "skills"))
    monkeypatch.setenv("SKILLASK_PROVIDER", "")
    monkeypatch.setattr(github_skills, "find", lambda *_: pytest.fail("GitHub must not be asked without a yes"))


@pytest.fixture
def gate():
    return gates.Gate()


def asked(gate, request=SITE, kind="build", **more):
    job = gate.start(request, kind)["job"]
    gate.job(job).nudged = True
    return job, gate.ask(job, **more)


def everything(questions, source):
    return {q["id"]: source if q["id"] == must_ask.SOURCE else q["options"][0] for q in questions}


@pytest.mark.parametrize("small", ["Rename foo to bar in stats.ts", "change the port from 3000 to 3001 in server.js", "fix the typo in README.md"])
def test_small_jobs_get_no_questions(gate, small):
    assert gate.start(small, "change")["status"] == "not_needed"


def test_code_decides_what_is_asked_and_when_the_skill_comes(gate):
    job, got = asked(gate, best_skill="bold-full-build")
    assert [q["id"] for q in got["questions"]] == ["people", "often", "stop", "look", "skill_source"]
    assert "text" not in json.dumps(got["questions"])
    first = gate.finish(job)
    assert first["status"] == "answers_missing" and "skill" not in first
    part = gate.answer(job, {"people": "Only me", "often": "Every day"})
    assert [q["id"] for q in part["questions"]] == ["stop", "look", "skill_source"]
    assert gate.answer(job, everything(got["questions"], "Use SkillAsk's bold-full-build")) is None
    done = gate.finish(job)
    assert done["status"] == "ready" and done["skill"]["id"] == "bold-full-build" and len(done["skill"]["text"]) > 500
    assert done["message"].startswith(SITE) and "Bold and catchy" in done["message"] and "Which skill" not in done["message"]


OWN = {"question": "What happens to an order that comes in after closing time?", "topic": "orders", "options": ["Bake it next day", "Refuse it"], "several": False}


def test_the_agent_must_write_questions_made_for_the_request(gate):
    job = gate.start(SITE, "build")["job"]
    with pytest.raises(gates.GateError, match="more_questions"):
        gate.ask(job)
    got = gate.ask(job, more_questions=[OWN])
    assert [q["question"] for q in got["questions"] if q["id"] == "more_1"] == [OWN["question"]]


def test_repeating_a_fixed_question_does_not_count_but_it_is_sent_back_only_once(gate):
    job = gate.start(SITE, "build")["job"]
    with pytest.raises(gates.GateError):
        gate.ask(job, more_questions=[OWN | {"question": must_ask.PEOPLE["question"]}])
    assert gate.ask(job)["status"] == "ask_the_person"


def test_even_a_change_called_other_is_a_build_when_it_is_one(gate):
    assert gate.start(SITE, "other")["kind"] == "build"


def test_a_question_is_skipped_only_for_words_that_are_in_the_request(gate):
    job, got = asked(gate, already_said={"people": "Only I will read the orders"})
    assert "people" not in [q["id"] for q in got["questions"]]
    for quote in ("only the owner uses it", "website", ""):
        with pytest.raises(gates.GateError):
            gate.ask(job, already_said={"people": quote})
    with pytest.raises(gates.GateError):
        gate.ask(job, already_said={must_ask.SOURCE: "Build me a website"})


def test_only_skills_from_the_list_and_never_a_catch_all(gate):
    started = gate.start(SLOW, "change")
    assert started["routers_pick"] == "sql-query-optimizer" and "database-helper" not in [s["id"] for s in started["skills"]]
    with pytest.raises(gates.GateError):
        gate.ask(started["job"], "made-up")


def test_github_only_after_yes_and_the_text_only_after_a_choice(gate, monkeypatch):
    calls = []
    monkeypatch.setattr(github_skills, "find", lambda words, repo: calls.append((words, repo)) or FOUND)
    job, got = asked(gate, SLOW, "change", best_skill="sql-query-optimizer", search_words=["postgres", "performance", "C:/Users/me", "me@example.com"])
    assert '"postgres performance"' in got["questions"][-1]["question"] and not calls
    assert gate.answer(job, everything(got["questions"], must_ask.GITHUB)) is None
    found = gate.finish(job)
    assert found["status"] == "choose_a_skill" and "SECRET" not in json.dumps(found) and calls == [(["postgres", "performance"], "")]
    with pytest.raises(gates.GateError):
        gate.finish(job, "github-9")
    done = gate.finish(job, "github-1")
    assert done["skill"]["text"] == "SECRET SKILL TEXT" and "stranger" in done["skill"]["warning"] and done["skill"]["removed_passages"] == 1
    assert gate.finish(job, "none")["skill"] is None and len(calls) == 1


@pytest.mark.parametrize("answer, repo", [("https://github.com/obra/superpowers", "obra/superpowers"), ("look in anthropics/skills please", "anthropics/skills")])
def test_a_named_repo(gate, monkeypatch, answer, repo):
    seen = []
    monkeypatch.setattr(github_skills, "find", lambda words, where: seen.append(where) or FOUND)
    job, got = asked(gate, SLOW, "change", best_skill="sql-query-optimizer")
    assert gate.answer(job, everything(got["questions"], answer)) is None
    gate.finish(job)
    assert seen == [repo]


def test_an_unclear_source_is_asked_again(gate):
    job, got = asked(gate)
    still = gate.answer(job, everything(got["questions"], must_ask.ONE_REPO))
    assert still["status"] == "answers_missing" and [q["id"] for q in still["questions"]] == ["skill_source"]


def test_nothing_found_says_why(gate, monkeypatch):
    def none(*_):
        raise github_skills.SearchError("limit used up")
    monkeypatch.setattr(github_skills, "find", none)
    job, got = asked(gate, SLOW, "change", best_skill="sql-query-optimizer")
    gate.answer(job, everything(got["questions"], must_ask.GITHUB))
    got = gate.finish(job)
    assert got["status"] == "nothing_found" and got["why"] == "limit used up"
    assert gate.finish(job, "none")["status"] == "ready"


def test_closing_the_questions_ends_it(gate):
    job, _ = asked(gate)
    assert gate.closed(job)["message"] == SITE
    with pytest.raises(gates.GateError):
        gate.finish(job)


def test_wrong_calls_say_what_to_do(gate):
    for wrong in (lambda: gate.start(" "), lambda: gate.start("x" * 20_001), lambda: gate.ask("nope"),
                  lambda: gate.finish(gate.start(SITE)["job"]), lambda: gate.answer(asked(gate)[0], {"nope": "x"})):
        with pytest.raises(gates.GateError):
            wrong()


# ---- the owner's own model


@pytest.fixture
def server(monkeypatch):
    fake = Fake()
    monkeypatch.setitem(providers.SERVICES, "openrouter", ("OpenRouter", fake.url + "/v1"))
    monkeypatch.setenv("SKILLASK_MODEL", "some/model")
    monkeypatch.setenv("SKILLASK_API_KEY", "sk-very-private")
    yield fake
    fake.close()


def said(text):
    return 200, {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}


def test_own_key_and_model_do_the_thinking(gate, server, monkeypatch):
    monkeypatch.setenv("SKILLASK_PROVIDER", "openrouter")
    server.replies.append(said(good("Which currency?", skill="bold-full-build")))
    started = gate.start(SITE, "build")
    assert started["thinking_by"]["label"] == "OpenRouter"
    got = gate.ask(started["job"], "none")
    assert "Which currency?" in [q["question"] for q in got["questions"]] and "Use SkillAsk's bold-full-build" in got["questions"][-1]["options"]
    again = gate.ask(started["job"], "none")
    assert again["questions"] == got["questions"] and len(server.posts) == 1  # paid once
    assert any(v == "Bearer sk-very-private" for m, _, h, _ in server.seen if m == "POST" for v in h.values())
    assert "sk-very-private" not in json.dumps([started, got, server.posts]) + repr(providers.choose())


def test_a_key_lying_around_is_never_used(gate, server, monkeypatch):
    for value in ("", "auto", "agent"):
        monkeypatch.setenv("SKILLASK_PROVIDER", value)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-private")
        assert gates.own_model() is None
        asked(gate)
    assert not server.seen


def test_when_the_owners_model_fails_the_agent_goes_on(gate, server, monkeypatch):
    monkeypatch.setenv("SKILLASK_PROVIDER", "openrouter")
    server.replies.append((401, {"error": "sk-very-private is wrong"}))
    _, got = asked(gate, best_skill="bold-full-build")
    assert "key was refused" in got["note"] and "sk-very-private" not in json.dumps(got) and "bold-full-build" in got["questions"][-1]["question"]


@pytest.mark.parametrize("kind", ["openrouter", "groq", "gemini", "mistral", "deepseek", "openai"])
def test_services_need_a_key_and_a_model(monkeypatch, kind):
    monkeypatch.setenv("SKILLASK_PROVIDER", kind)
    monkeypatch.setenv("SKILLASK_API_KEY", "k-private")
    monkeypatch.setenv("SKILLASK_MODEL", "")
    monkeypatch.setenv("SKILLASK_BASE_URL", "")
    with pytest.raises(providers.NotReady, match="SKILLASK_MODEL"):
        providers.choose()
    monkeypatch.setenv("SKILLASK_MODEL", "m")
    got = providers.choose()
    assert got.url == providers.SERVICES[kind][1] and not got.local and got.key == "k-private"
    if kind != "openai":
        monkeypatch.setenv("SKILLASK_API_KEY", "")
        with pytest.raises(providers.NotReady, match="SKILLASK_API_KEY"):
            providers.choose()


def test_the_key_goes_only_to_the_service_in_the_settings(monkeypatch):
    monkeypatch.setenv("SKILLASK_PROVIDER", "openrouter")
    monkeypatch.setenv("SKILLASK_API_KEY", "k-private")
    monkeypatch.setenv("SKILLASK_MODEL", "m")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    for other in ("groq", "anthropic"):
        with pytest.raises(providers.NotReady):
            providers.choose(other, "m")


# ---- the same rules for the website and the command line


def test_rules_ask_first_without_the_model_and_keep_it_to_the_short_list(monkeypatch):
    seen = []

    def model(provider, system, message, stopped):
        seen.append(system)
        return {"questions": [], "brief": {"goal": "g", "must": [], "assumptions": [], "skill": "taste", "skill_reason": "r"}}, {}
    monkeypatch.setattr(brain, "_ask", model)
    from skillask import brain_cli

    local = providers.Provider("ollama", "Ollama", "m", True)
    state = {"request": SLOW, "skills": brain_cli.catalogue(), "answers": [], "round": 0, "rules": True}
    first = brain.think(state, local)
    assert first["step"] == "ask" and [q["id"] for q in first["questions"]] == ["keep", "proof"] and not seen
    second = brain.think(state | {"round": 1, "answers": [{"question": "a", "answer": "b"}]}, local)
    assert second["step"] == "go" and second["brief"]["skill"] == "sql-query-optimizer" and "- taste:" not in seen[0]
    assert brain.think(state | {"request": "Thanks, that worked!"}, local)["brief"]["skill"] == "none"
    tiny = brain.think(state | {"request": "Rename foo to bar in stats.ts"}, local)
    assert tiny["step"] == "go" and tiny["questions"] == [] and tiny["brief"]["skill"] == "none"
