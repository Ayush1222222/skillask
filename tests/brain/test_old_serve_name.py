"""The frozen benchmark starts the router daemon as `serve --idle-minutes N`. That must not become the web server."""

import pytest

from skillgate import cli, web


@pytest.fixture(autouse=True)
def no_web(monkeypatch):
    monkeypatch.setattr(web, "serve", lambda *_: pytest.fail("the web server was started"))


def test_serve_with_idle_minutes_is_the_daemon(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.daemon, "serve", lambda *args: calls.append(args) or "idle")
    assert cli.main(["serve", "--idle-minutes", "10"]) == 0
    assert cli.main(["serve", "--port", "5000", "--idle-minutes", "3"]) == 0
    assert cli.main(["daemon"]) == 0
    assert calls == [(0, 10.0), (5000, 3.0), (0, 30.0)]


def test_serve_stop_stops_the_daemon(monkeypatch, capsys):
    monkeypatch.setattr(cli.daemon, "stop", lambda: "stopped it")
    assert cli.main(["serve", "--stop"]) == 0 and "stopped it" in capsys.readouterr().out


def test_plain_serve_is_the_web_server(monkeypatch):
    calls = []
    monkeypatch.setattr(web, "serve", lambda *args: calls.append(args) or 0)
    assert cli.main(["serve", "--model", "m"]) == 0 and calls == [(web.PORT, "", "m")]
