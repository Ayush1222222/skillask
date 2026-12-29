from __future__ import annotations

import json
import subprocess
import sys
import time

import pytest
from brain_fakes import chat, claude, good, hang_up, ollama, trickle

from skillgate import brain, cli, providers

KEY = "sk-very-secret-123"
SKILLS = [{"id": "real", "about": "Does a thing.", "record": "Not tested yet."}]


def think(request="Write stock.py", **state):
    return brain.think({"request": request, "skills": SKILLS} | state)



# --------------------------------------------------------------------------- choosing


def test_nothing_running_says_what_to_do():
    got = think()
    assert got["step"] == "not_asked" and "ollama pull" in got["reason"] and got["questions"] == [] and got["brief"] is None


def test_a_local_model_is_found_without_settings(with_ollama):
    chosen = providers.choose()
    assert (chosen.kind, chosen.model, chosen.local) == ("ollama", "small:1b", True)


def test_ollama_without_a_model(with_ollama):
    with_ollama.lists["/api/tags"] = (200, {"models": []})
    with pytest.raises(providers.NotReady, match="has no model. Run: ollama pull"):
        providers.choose()


def test_cloud_and_embedding_models_are_never_picked(with_ollama):
    with_ollama.lists["/api/tags"] = (200, {"models": [
        {"name": "big:cloud"}, {"name": "big:120b-cloud"}, {"name": "alias", "remote_host": "https://ollama.com:443"}, {"name": "x", "remote_model": "y"},
        {"name": "nomic-embed-text"}, {"name": "vectors", "capabilities": ["embedding"]}]})
    assert providers.ollama_models(with_ollama.url) == []
    with pytest.raises(providers.NotReady):
        providers.choose()


def test_the_automatic_choice_never_uses_a_key_or_leaves_this_computer(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.setenv("SKILLGATE_API_KEY", KEY)
    monkeypatch.setenv("OLLAMA_HOST", "http://models.example.com:11434")
    called = []
    monkeypatch.setattr(providers, "fetch", lambda url, headers, *a, **k: called.append((url, headers)) or {"models": []})
    monkeypatch.setattr(providers, "SERVERS", (("LM Studio", "http://127.0.0.1:1234/v1"),))
    with pytest.raises(providers.NotReady):
        providers.choose()
    assert called and all(url.startswith("http://127.0.0.1:") and not headers for url, headers in called)


def test_other_local_servers_are_found(fake, monkeypatch):
    fake.lists["/v1/models"] = (200, {"data": [{"id": "text-embedding-x"}, {"id": "local-chat"}]})
    monkeypatch.setattr(providers, "SERVERS", (("LM Studio", fake.url + "/v1"),))
    chosen = providers.choose()
    assert (chosen.kind, chosen.label, chosen.model, chosen.local) == ("openai", "LM Studio", "local-chat", True)


@pytest.mark.parametrize("reply", [(200, b"<html>"), (200, []), (200, {"data": "no"}), (500, {}), hang_up])
def test_something_else_on_the_port_is_ignored(fake, monkeypatch, reply):
    fake.lists["/v1/models"] = reply
    monkeypatch.setattr(providers, "SERVERS", (("vLLM", fake.url + "/v1"),))
    assert providers.find() == []


def test_a_base_address_alone_is_not_enough(monkeypatch):
    monkeypatch.setenv("SKILLGATE_BASE_URL", "https://api.example.com/v1")
    with pytest.raises(providers.NotReady, match="SKILLGATE_PROVIDER"):
        providers.choose()


@pytest.mark.parametrize("settings, message", [
    ({"SKILLGATE_PROVIDER": "openai", "SKILLGATE_BASE_URL": "https://api.example.com/v1"}, "SKILLGATE_MODEL"),
    ({"SKILLGATE_PROVIDER": "openai", "SKILLGATE_BASE_URL": "http://api.example.com/v1", "SKILLGATE_MODEL": "m", "SKILLGATE_API_KEY": KEY}, "unprotected"),
    ({"SKILLGATE_PROVIDER": "openai", "SKILLGATE_BASE_URL": f"https://user:{KEY}@example.com/v1", "SKILLGATE_MODEL": "m"}, "must look like"),
    ({"SKILLGATE_PROVIDER": "openai", "SKILLGATE_BASE_URL": f"https://example.com/v1?key={KEY}", "SKILLGATE_MODEL": "m"}, "must look like"),
    ({"SKILLGATE_PROVIDER": "openai", "SKILLGATE_BASE_URL": "file:///etc/passwd", "SKILLGATE_MODEL": "m"}, "must look like"),
    ({"SKILLGATE_PROVIDER": "openai", "SKILLGATE_BASE_URL": "http://127.0.0.1:notaport", "SKILLGATE_MODEL": "m"}, "must look like"),
    ({"SKILLGATE_PROVIDER": "anthropic"}, "ANTHROPIC_API_KEY is not set"),
    ({"SKILLGATE_PROVIDER": "gpt"}, "must be one of"),
])
def test_bad_settings_are_explained_without_the_key(monkeypatch, settings, message):
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(providers.NotReady, match=message) as error:
        providers.choose()
    assert KEY not in str(error.value)


def test_a_model_that_is_not_installed(with_ollama):
    for kind in ("", "ollama"):
        with pytest.raises(providers.NotReady, match="other:7b"):
            providers.choose(kind, "other:7b")


def test_a_chosen_provider_never_falls_over_to_another(with_ollama, monkeypatch):
    monkeypatch.setenv("SKILLGATE_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    monkeypatch.setattr(providers, "ANTHROPIC", "http://127.0.0.1:9/v1/messages")
    monkeypatch.setattr(providers, "TRIES", 1)
    assert think()["step"] == "not_asked" and not with_ollama.posts


def test_settings_come_from_the_env_file(tmp_path, monkeypatch):
    home = tmp_path / "other-home"
    home.mkdir()
    (home / ".env").write_text(f"SKILLGATE_PROVIDER=openai\nSKILLGATE_BASE_URL=https://api.example.com/v1\nSKILLGATE_MODEL=m\nSKILLGATE_API_KEY={KEY}\n")
    monkeypatch.setenv("SKILLGATE_HOME", str(home))
    chosen = providers.choose()
    assert chosen.model == "m" and chosen.key == KEY and not chosen.local
    assert KEY not in repr(chosen) + json.dumps(chosen.public()) and "example.com/v1" not in repr(chosen)


# --------------------------------------------------------------------------- each protocol


def test_ollama_is_held_to_the_form(with_ollama):
    with_ollama.replies.append(ollama(good("Who uses it?", skill="made-up")))
    got = think()
    sent = with_ollama.posts[0]
    assert got["step"] == "ask" and got["brief"]["skill"] == "none"
    assert got["model"] == {"provider": "ollama", "label": "Ollama", "model": "small:1b", "local": True}
    assert sent["format"] == brain.SCHEMA and sent["stream"] is False and sent["think"] is False
    assert sent["options"]["num_ctx"] >= 8192 and sent["options"]["num_predict"] > 0
    assert "- real: Does a thing." in sent["messages"][0]["content"] and "skills" not in json.loads(sent["messages"][1]["content"])


def test_ollama_model_that_only_works_while_thinking(with_ollama):
    with_ollama.replies += [(400, {"error": "cannot disable thinking"}), ollama(good())]
    assert think()["step"] == "go" and "think" not in with_ollama.posts[1]


def test_a_request_that_does_not_fit_is_not_cut_off(with_ollama):
    got = think("x" * 60_000)
    assert got["step"] == "not_asked" and "too long" in got["reason"] and not with_ollama.posts


@pytest.fixture
def openai(fake, monkeypatch):
    for name, value in (("PROVIDER", "openai"), ("BASE_URL", fake.url + "/v1"), ("MODEL", "m"), ("API_KEY", KEY)):
        monkeypatch.setenv(f"SKILLGATE_{name}", value)
    return fake


def test_openai_compatible_server(openai):
    openai.replies.append(chat("<think>Let me see {hm}</think>\n```json\n" + good("Who?") + "\n```"))
    assert think()["step"] == "ask"
    _, path, headers, body = openai.seen[-1]
    assert path == "/v1/chat/completions" and headers["authorization"] == f"Bearer {KEY}"
    assert body["response_format"]["json_schema"]["schema"] == brain.SCHEMA and KEY not in json.dumps(body) + path


def test_a_server_that_does_not_know_the_form_is_asked_without_it(openai):
    openai.replies += [(400, {}), chat(good())]
    assert think()["step"] == "go" and "response_format" not in openai.posts[1]


@pytest.fixture
def anthropic(fake, monkeypatch):
    monkeypatch.setenv("SKILLGATE_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    monkeypatch.setattr(providers, "ANTHROPIC", fake.url + "/v1/messages")
    return fake


def test_anthropic(anthropic):
    anthropic.replies.append(claude(good("Who?")))
    got = think()
    _, _, headers, body = anthropic.seen[-1]
    assert got["step"] == "ask" and got["model"]["local"] is False and headers["x-api-key"] == KEY
    assert body["model"] == providers.CLAUDE and body["messages"][0]["role"] == "user" and body["output_config"]["format"]["schema"] == brain.SCHEMA
    assert "thinking" not in body and "temperature" not in body


@pytest.mark.parametrize("stop, times", [("refusal", 1), ("max_tokens", 2), ("schema_enforcement_failed", 2)])
def test_anthropic_answers_that_did_not_finish(anthropic, stop, times):
    anthropic.replies += [claude(good("Who?"), stop)] * 2
    assert think()["step"] == "not_asked" and len(anthropic.posts) == times


# --------------------------------------------------------------------------- answers that can't be used


BAD = ["", "I would ask who uses it.", "{", "[]", '{"questions": []}', '{"questions": "none", "brief": {}}', '{"questions": [], "brief": "x"}',
       json.dumps({"questions": [{"question": "One choice?", "options": ["A"]}], "brief": {}}),
       json.dumps({"questions": [{"question": "Same?", "options": ["Yes", " yes "]}], "brief": {}}),
       json.dumps({"questions": [None, 5, {"question": 5, "options": 5}], "brief": {}}), '{"a":' * 3000, "{" * 3000]


@pytest.mark.parametrize("text", BAD)
def test_a_bad_answer_is_repaired_once(with_ollama, text):
    with_ollama.replies += [ollama(text), ollama(good("Who?"))]
    got = think()
    assert got["step"] == "ask" and got["call"]["repaired"] is True
    assert "can't be used" in with_ollama.posts[1]["messages"][-1]["content"]


@pytest.mark.parametrize("text", BAD)
def test_two_bad_answers_mean_not_asked(with_ollama, text):
    with_ollama.replies += [ollama(text)] * 3
    got = think()
    assert got["step"] == "not_asked" and got["questions"] == [] and got["brief"] is None and "twice" in got["reason"]
    assert len(with_ollama.posts) == 2


def test_a_cut_off_answer_is_not_used(with_ollama):
    with_ollama.replies += [ollama(good("Who?"), done_reason="length")] * 2
    assert "cut off" in think()["reason"]


def test_the_good_questions_of_a_mixed_answer_stay():
    got = brain.check({"questions": [{"question": " Who\n uses it? ", "options": ["Me", "Us"]}, {"question": "Bad", "options": []}], "brief": {}})
    assert got["questions"] == [{"question": "Who uses it?", "topic": "", "options": ["Me", "Us"], "several": False}]
    assert got["brief"] == {"goal": "", "must": [], "assumptions": [], "skill": "", "skill_reason": ""}


def test_very_long_texts_are_shortened():
    got = brain.check({"questions": [{"question": "q" * 9999, "options": ["a" * 9999, "b"]}] * 99, "brief": {"must": ["m" * 9999] * 99}})
    assert len(got["questions"]) == 20 and len(got["questions"][0]["question"]) == 500 and len(got["brief"]["must"]) == 20


# --------------------------------------------------------------------------- connections


def test_the_time_limit_is_real_time(with_ollama, monkeypatch):
    with_ollama.replies.append(trickle)
    started = time.monotonic()
    with pytest.raises(providers.BrainError, match="no answer within"):
        providers.fetch(with_ollama.url + "/x", {}, {}, seconds=0.5)
    assert time.monotonic() - started < 3


def test_a_call_can_be_cancelled(with_ollama):
    with_ollama.replies.append(trickle)
    since = time.monotonic()
    got = brain.think({"request": "x"}, stopped=lambda: time.monotonic() - since > 1)
    assert got["step"] == "not_asked" and "cancelled" in got["reason"] and time.monotonic() - since < 5


@pytest.mark.parametrize("reply, words", [((401, {"error": KEY}), "key was refused"), ((429, {}), "too busy"), ((500, {}), "HTTP 500"),
                                          ((302, {}), "HTTP 302"), (hang_up, "connection broke"), ((200, b"x"), "not JSON"), ((200, [1]), "unknown form")])
def test_errors_are_plain_and_hold_no_secrets(openai, reply, words):
    openai.replies += [reply] * 2
    got = think()
    assert got["step"] == "not_asked" and words in got["reason"] and KEY not in json.dumps(got)


def test_a_reply_that_is_too_large(with_ollama, monkeypatch):
    monkeypatch.setattr(providers, "MAX_REPLY", 100)
    with_ollama.replies += [ollama(good("Who?"))] * 2
    with pytest.raises(providers.BadAnswer, match="too large"):
        providers.fetch(with_ollama.url + "/x", {}, {}, seconds=5)


def test_connecting_is_tried_again_but_a_sent_request_is_not(with_ollama, monkeypatch):
    real, tries = providers.http.client.HTTPConnection.connect, []

    def connect(self):
        tries.append(1)
        if len(tries) < 3:
            raise ConnectionRefusedError
        real(self)

    monkeypatch.setattr(providers.http.client.HTTPConnection, "connect", connect)
    monkeypatch.setattr(providers.time, "sleep", lambda _: None)
    with_ollama.replies.append(ollama(good()))
    assert providers.fetch(with_ollama.url + "/x", {}, {}, seconds=5, tries=3)
    with_ollama.replies += [hang_up] * 3
    with pytest.raises(providers.BrainError):
        providers.fetch(with_ollama.url + "/x", {}, {}, seconds=5, tries=3)
    assert len(with_ollama.posts) == 2


def test_proxy_settings_are_ignored(with_ollama, monkeypatch):
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    with_ollama.replies.append(ollama(good()))
    assert think()["step"] == "go"


# --------------------------------------------------------------------------- what the person gets


def test_failure_gives_the_request_back_unchanged(tmp_path, capsys):
    assert cli.main(["think", "Write stock.py", "--cwd", str(tmp_path)]) == 3
    shown = capsys.readouterr().out
    assert "Not asked, because no model is running" in shown and shown.rstrip().endswith("Write stock.py")


def test_failure_for_programs(tmp_path, capsys):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"request": "Write stock.py"}), encoding="utf-8")
    assert cli.main(["think", "--state", str(state)]) == 3
    got = json.loads(capsys.readouterr().out)
    assert got["step"] == "not_asked" and got["message"] == "Write stock.py" and got["questions"] == []


def test_a_failure_in_the_second_round_keeps_the_answers(with_ollama, tmp_path):
    from skillgate import brain_cli

    with_ollama.replies += [ollama(good("Who?")), (500, {})]
    shown = []
    got = brain_cli.talk("Write stock.py", str(tmp_path), lambda _: "all of us", shown.append)
    assert got["step"] == "not_asked" and got["message"].endswith("- Who? all of us") and any("Not asked again" in s for s in shown)


def test_models_and_doctor(with_ollama, capsys):
    assert cli.main(["models"]) == 0 and "small:1b" in capsys.readouterr().out
    assert cli.main(["models", "--model", "nope"]) == 1
    capsys.readouterr()
    assert cli.main(["doctor"]) == 1  # the empty test folder has no skills
    shown = capsys.readouterr().out
    assert "ok   Model: small:1b (Ollama), runs on this computer" in shown and "FIX  Skills" in shown


def test_doctor_does_not_call_a_paid_provider(anthropic, capsys):
    cli.main(["doctor"])
    shown = capsys.readouterr().out
    assert "remote" in shown and KEY not in shown and not anthropic.seen


def test_help_works_without_the_router(tmp_path):
    code = "import sys; import skillgate.cli; sys.exit('router' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=tmp_path, timeout=60).returncode == 0
