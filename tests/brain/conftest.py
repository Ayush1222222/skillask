"""Fake model servers. No test here needs a real model, a key, the internet or the settings of this computer."""

from __future__ import annotations

import os

import pytest
from brain_fakes import Fake

from skillask import brain, library, providers

library._index()  # reads our own skills once, before the tests below hide this computer's folders


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch, tmp_path):
    for name in list(os.environ):
        if name.startswith("SKILLASK_") or name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OLLAMA_HOST"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SKILLASK_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(providers, "SERVERS", ())  # and don't look at what runs on this computer
    monkeypatch.setattr(providers, "OLLAMA", "http://127.0.0.1:9")

    def no_claude(*_, **__):
        raise AssertionError("a test tried to start Claude Code")

    monkeypatch.setattr(brain, "_claude", no_claude)


@pytest.fixture
def fake():
    server = Fake()
    yield server
    server.close()


@pytest.fixture
def with_ollama(fake, monkeypatch):
    fake.lists["/api/tags"] = (200, {"models": [{"name": "small:1b"}]})
    monkeypatch.setattr(providers, "OLLAMA", fake.url)
    return fake
