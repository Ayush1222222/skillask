"""Signing in to OpenRouter instead of pasting a key. The browser and OpenRouter are stand-ins."""

import base64
import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from brain_fakes import Fake
from test_own_key import Quiet

from skillask import own_key, providers, web

KEY = "sk-or-v1-from-the-sign-in-0123456789"


@pytest.fixture
def app(monkeypatch, tmp_path):
    fake, pages = Fake(), []
    monkeypatch.setitem(providers.SERVICES, "openrouter", ("OpenRouter", fake.url))
    monkeypatch.setattr(own_key.webbrowser, "open", lambda url: pages.append(url) or True)
    server = web.Server(0, engine=Quiet(), brains=own_key.Brains(tmp_path / "brain.json"))
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    server.fake, server.pages, server.file = fake, pages, tmp_path / "brain.json"
    yield server
    server.shutdown()
    server.server_close()
    fake.close()


def start(app):
    assert app.brain({"do": "signin", "service": "openrouter"})["signing"] is True
    at = urlsplit(app.pages[-1])
    return at, {k: v[0] for k, v in parse_qs(at.query).items()}


def visit(url, **headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as reply:
            return reply.status, reply.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def test_a_sign_in_gives_a_key_that_nobody_sees(app):
    at, sent = start(app)
    assert at.scheme == "https" and at.netloc == "openrouter.ai" and at.path == "/auth"
    assert sent["callback_url"] == f"http://127.0.0.1:{app.server_port}/signin" and sent["code_challenge_method"] == "S256" and sent["limit"] == "5"
    app.fake.replies.append((200, {"key": KEY}))
    code, page = visit(f"{sent['callback_url']}?{urlencode({'code': 'abc', 'state': sent['state']})}", **{"Sec-Fetch-Site": "cross-site"})
    assert code == 200 and "You are signed in" in page and KEY not in page
    asked = app.fake.posts[0]
    made = base64.urlsafe_b64encode(hashlib.sha256(asked["code_verifier"].encode()).digest()).rstrip(b"=").decode()
    assert asked["code"] == "abc" and made == sent["code_challenge"] and asked["code_verifier"] not in app.pages[0]
    shown = app.brain({})
    assert not shown["signing"] and not shown["problem"] and next(s for s in shown["services"] if s["id"] == "openrouter")["key"] is True
    assert app.brains.keys["openrouter"] == KEY and KEY not in json.dumps(shown)
    assert not app.file.exists() or KEY not in app.file.read_text(encoding="utf-8")
    assert shown["use"] == "qwen"  # a paid model is never picked by itself
    assert visit(f"{sent['callback_url']}?code=abc&state={sent['state']}")[0] == 400 and len(app.fake.posts) == 1


@pytest.mark.parametrize("query", ["", "code=abc", "state=x&code=abc", "state=&code=abc", "state=%D0%BA&code=abc", "error=access_denied"])
def test_a_page_that_guesses_changes_nothing(app, query):
    _, sent = start(app)
    assert visit(f"{sent['callback_url']}?{query}")[0] == 400
    assert not app.fake.posts and not app.brains.keys and app.brain({})["signing"] is True


def test_nothing_comes_in_when_nobody_signs_in(app):
    assert visit(f"http://127.0.0.1:{app.server_port}/signin?code=abc&state=")[0] == 400
    _, sent = start(app)
    back = f"{sent['callback_url']}?code=abc&state={sent['state']}"
    assert app.brain({"do": "stop", "service": "openrouter"})["signing"] is False and visit(back)[0] == 400
    _, sent = start(app)
    app.brains.waiting = (*app.brains.waiting[:2], time.monotonic() - 1)
    assert app.brain({})["signing"] is False and visit(f"{sent['callback_url']}?code=abc&state={sent['state']}")[0] == 400
    assert not app.fake.posts


@pytest.mark.parametrize("reply", [(400, {"error": {"message": "Invalid code"}}), (200, {}), (200, []), (200, {"key": 5}), (200, b"<html>")])
def test_a_refused_code_is_said_plainly(app, reply):
    _, sent = start(app)
    app.fake.replies.append(reply)
    assert visit(f"{sent['callback_url']}?code=abc&state={sent['state']}")[0] == 400
    shown = app.brain({})
    assert "didn't finish" in shown["problem"] and not shown["signing"] and not app.brains.keys
    start(app)
    assert app.brain({})["problem"] == ""


def test_no_browser_and_other_services(app, monkeypatch):
    with pytest.raises(web.WebError):
        app.brain({"do": "signin", "service": "openai"})
    monkeypatch.setattr(own_key.webbrowser, "open", lambda url: False)
    with pytest.raises(web.WebError) as error:
        app.brain({"do": "signin", "service": "openrouter"})
    assert "Paste a key" in str(error.value) and app.brain({})["signing"] is False


def test_the_plain_server_has_no_sign_in():
    with web.Server(0) as plain:
        threading.Thread(target=plain.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        assert visit(f"http://127.0.0.1:{plain.server_port}/signin?code=a&state=b")[0] == 404
        plain.shutdown()
