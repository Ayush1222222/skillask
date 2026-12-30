"""Services with the person's own key. The stand-in refuses what the real ones refuse, by their documentation of December 2026."""

from __future__ import annotations

import json
import sys

import pytest

from brain_fakes import chat, claude
from skillask import decide, mind, own_key, providers, web

KEY = "sk-test-0123456789"
REFUSED = {"minItems", "maxItems", "minimum", "maximum"}


def _keywords(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {w for v in value.values() for w in _keywords(v)}
    return {w for v in value for w in _keywords(v)} if isinstance(value, list) else set()


ANSWERS = {
    "size": {"size": "new", "language": "English", "thing": "A register", "decisions": [{"decision": f"What about side number {w}?", "said": ""} for w in ("apples", "pears", "plums", "figs", "nuts")], "search": ["a", "b", "c"]},
    "opened": {"opened": "", "question": "Who opens it in the morning?", "options": ["Me", "Everyone", "Nobody"]},
    "pick": {"job": "a register", "pick": 1, "teaches": "a register", "same": True, "need": "n", "why": "w", "fit": "made for this job"},
}


def strict(fake, *, forms=("json_schema",), effort=True):
    """Answers like a service that holds a model to a form, and says 400 to anything it doesn't know."""
    def answer(handler):
        fake.replies.append(answer)
        path, headers, body = fake.seen[-1][1:]
        ours = path == "/v1/messages"
        form = body.get("output_config", {}).get("format") if ours else body.get("response_format")
        schema = (form or {}).get("schema") or (form or {}).get("json_schema", {}).get("schema") or {}
        bad = _keywords(schema) & REFUSED or (form or {"type": None})["type"] not in (*forms, None) or ours and "effort" in body["output_config"] and not effort
        if (headers.get("x-api-key") if ours else headers.get("authorization", headers.get("Authorization"))) not in (KEY, f"Bearer {KEY}"):
            return handler.answer((401, {}))
        if bad:
            return handler.answer((400, {}))
        said = body["messages"][-1]["content"]
        wanted = next(iter(schema.get("properties", {})), "") or json.loads(said[said.rindex('\n{"type"') + 1:])["required"][0]
        wanted = "pick" if wanted == "job" else wanted
        text = json.dumps(ANSWERS[wanted])
        return handler.answer(claude(text) if ours else chat(text if form else f"Sure!\n```json\n{text}\n```"))
    fake.replies.append(answer)


@pytest.fixture
def services(fake, monkeypatch):
    monkeypatch.setattr(providers, "ANTHROPIC", f"{fake.url}/v1/messages")
    monkeypatch.setattr(providers, "SERVICES", {k: (label, fake.url) for k, (label, _) in providers.SERVICES.items()})
    return fake


def _whole_job(kind) -> dict:
    provider = providers.service(kind, KEY, "m")
    model = lambda call: providers.ask(provider, call["messages"], call["schema"], seconds=5)  # noqa: E731
    s = mind.think(mind.begin("a register for our club"), model)
    return mind.think(mind.enough(s), model)


@pytest.mark.parametrize(("kind", "forms", "effort"), [("anthropic", ("json_schema",), True), ("anthropic", ("json_schema",), False), ("openai", ("json_schema",), True), ("groq", ("json_object",), True), ("mistral", (), True)])
def test_a_whole_job_on_a_strict_service(services, kind, forms, effort):
    strict(services, forms=forms, effort=effort)
    s = _whole_job(kind)
    assert s["phase"] == "done" and s["skill"]["how"] == "route" and len(s["decisions"]) == 5
    assert KEY not in json.dumps(services.posts) + json.dumps(s)


def test_deepseek_is_only_asked_for_what_it_knows(services, monkeypatch):
    seen = []
    monkeypatch.setattr(providers, "fetch", lambda url, headers, body, **_: seen.append(body) or chat("{}")[1])
    call = decide.understand("x")
    providers.ask(providers.Provider("openai", "DeepSeek", "m", False, "https://api.deepseek.com/v1", KEY), call["messages"], call["schema"], seconds=5)
    assert [b["response_format"] for b in seen] == [{"type": "json_object"}] and "JSON schema" in seen[0]["messages"][-1]["content"]


def test_counts_are_said_in_words():
    plain = providers._plain(decide.understand("x")["schema"])
    assert plain["properties"]["decisions"]["description"] == "exactly 5 items" and not _keywords(plain) & REFUSED
    assert plain["properties"]["size"]["type"] == "string"
    assert providers._plain(decide.choose("x", {"thing": "y"}, [], [{"name": "a", "about": "b"}] * 4)["schema"])["properties"]["pick"]["description"] == "1 to 4"


def test_answers_that_only_nearly_fit_are_read():
    asked = decide.read_question('Here: {} ```json\n{"question":"Who opens it?","options":["A","B","C","D","E","F"],"opened":""}```', "x", [])
    assert asked["question"] == "Who opens it?" and len(asked["options"]) == 4
    assert "refused" in decide.read_question('{"question":"Who opens it?","options":"A or B"}', "x", [])
    got = decide.read_choose('{"pick":"1","same":"True","fit":"Made for this job"}', [{"id": "a"}])
    assert got["id"] == "a" and got["fit"] == 1.0
    assert decide.read_build('{"name":"X","must":"a","steps":3}') is None


# --------------------------------------------------------------------------- lists of models


def test_lists_hold_only_models_that_talk(services):
    services.lists["/models"] = (200, {"data": [{"id": "models/big", "created": 1}, {"id": "new-instruct", "created": 5}, {"id": "text-embedding-3"}, {"id": "whisper-1"}, {"id": "off", "capabilities": {"completion_chat": False}}]})
    assert providers.service_models("mistral", KEY) == ["new-instruct", "big"]
    services.lists["/v1/models?limit=1000"] = (200, {"data": [{"id": "claude-x"}]})
    assert providers.service_models("anthropic", KEY) == ["claude-x"]


def test_openrouter_shows_its_list_to_anyone_so_the_key_is_checked(services):
    services.lists["/models"] = (200, {"data": [{"id": "a/b", "architecture": {"output_modalities": ["text"]}}, {"id": "a/pic", "architecture": {"output_modalities": ["image", "text"]}}]})
    services.lists["/key"] = (401, {})
    with pytest.raises(providers.Status, match="key was refused"):
        providers.service_models("openrouter", KEY)
    services.lists["/key"] = (200, {})
    assert providers.service_models("openrouter", KEY) == ["a/b"]


def test_google_says_400_to_a_wrong_key(services):
    services.lists["/models"] = (400, {})
    with pytest.raises(providers.Status, match="key was refused"):
        providers.service_models("gemini", KEY)


# --------------------------------------------------------------------------- keeping the key


def test_the_key_is_kept_encrypted_and_comes_back(services, tmp_path):
    services.lists["/models"] = (200, {"data": [{"id": "m"}]})
    file = tmp_path / "brain.json"
    brains = own_key.Brains(file)
    assert brains.list_models("openai", f' "{KEY}"\n') == ["m"]
    brains.choose("openai", "m")
    assert brains.provider().key == KEY and KEY not in json.dumps(brains.state()) + repr(brains) + repr(brains.provider())
    if sys.platform != "win32":
        assert not file.exists()
        return
    assert KEY not in file.read_text(encoding="utf-8")
    again = own_key.Brains(file)
    assert again.provider().key == KEY and again.provider().model == "m"
    again.forget("openai")
    assert again.provider() is None and '"keys": {}' in file.read_text(encoding="utf-8")


def test_a_refused_key_is_not_kept(services, tmp_path):
    services.lists["/models"] = (401, {})
    brains = own_key.Brains(tmp_path / "brain.json")
    with pytest.raises(providers.Status):
        brains.list_models("openai", KEY)
    assert not brains.keys and not (tmp_path / "brain.json").exists()


@pytest.mark.parametrize("text", ["", "{", "[]", '{"use":"openai"}', '{"use":"openai","keys":{"openai":"AAAA"},"models":{"openai":"m"}}', '{"keys":[1]}'])
def test_a_broken_file_means_qwen(tmp_path, text):
    (tmp_path / "b.json").write_text(text, encoding="utf-8")
    assert own_key.Brains(tmp_path / "b.json").provider() is None


@pytest.mark.parametrize("bad", ["", "short", "two words in a key", "ключ-ключ-ключ", None, "a\nb-long-enough"])
def test_what_is_no_key_is_refused_without_repeating_it(bad):
    with pytest.raises(ValueError) as error:
        own_key.clean(bad)
    assert not bad or bad not in str(error.value)


# --------------------------------------------------------------------------- in the app


class Quiet:
    """Stands in for the engine: Qwen must not start while a service thinks."""

    wanted, step = True, "resting"

    def ask(self, *_):
        raise AssertionError("Qwen was asked")

    def want(self, yes):
        self.wanted = yes

    def state(self):
        return {"step": self.step}


def _app(tmp_path):
    return web.Server(0, engine=Quiet(), keep=tmp_path / "jobs.json", brains=own_key.Brains(tmp_path / "brain.json"))


def test_the_app_asks_the_chosen_service_and_never_shows_the_key(services, tmp_path, monkeypatch):
    for name in ("SKILLASK_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "sk-from-the-environment")
    services.lists["/models"] = (200, {"data": [{"id": "m"}]})
    strict(services)
    with _app(tmp_path) as app:
        assert app.brain({"do": "models", "service": "openai", "key": KEY})["models"] == ["m"]
        shown = app.brain({"do": "use", "service": "openai", "model": "m"})
        assert shown["use"] == "openai" and app.engine.wanted is False and app.qwen({}) == {"step": "service", "name": "m", "label": "OpenAI"}
        got = app.talk({"request": "a register for our club"}, lambda: False)
        got = app.talk({"id": got["id"], "do": "enough"}, lambda: False)
        assert got["state"]["phase"] == "done" and got["state"]["by"] == "m"
        assert KEY not in json.dumps([shown, got]) + (tmp_path / "jobs.json").read_text(encoding="utf-8") and "from-the-environment" not in str(services.seen)
        assert app.brain({"do": "use", "service": "qwen"})["use"] == "qwen" and app.engine.wanted is True


@pytest.mark.parametrize(("body", "code"), [({"do": "models", "service": "openai"}, 400), ({"do": "use", "service": "openai", "model": "m"}, 400), ({"do": "use", "service": "http://evil", "model": "m"}, 400),
                                            ({"do": "models", "service": ["x"]}, 400), ({"do": "models", "service": "openai", "key": 5}, 400), ({"url": "http://evil"}, 400), ({"do": "steal", "service": "openai"}, 400)])
def test_the_page_can_only_name_known_services(services, tmp_path, body, code):
    with _app(tmp_path) as app, pytest.raises(web.WebError) as error:
        app.brain(body)
    assert error.value.code == code


def test_only_the_app_has_this(services):
    with web.Server(0) as plain, pytest.raises(web.WebError) as error:
        plain.brain({})
    assert error.value.code == 404
