"""The button "Send to Claude". Nothing here opens Claude."""

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from skillask import in_page, to_claude

HARD = 'A shop & café: 100% "mine" #1?\nनमस्ते 🙂 +tax; $(calc) `x` &folder=C:\\'


def setup(monkeypatch, *schemes):
    links = []
    monkeypatch.setattr(to_claude, "_start", links.append)
    monkeypatch.setattr(to_claude, "_opens", lambda scheme: scheme in schemes)
    return links


def test_the_app_comes_first_and_gets_the_exact_message(monkeypatch):
    links = setup(monkeypatch, "claude", "claude-cli")
    assert to_claude.send(HARD) == {"where": "app", "filled": True}
    at = urlsplit(links[0])
    assert (at.scheme, at.netloc, at.path) == ("claude", "code", "/new")
    assert parse_qs(at.query) == {"q": [HARD]}
    assert links[0].isascii() and not set(links[0]) & set('"\'` \n\\$')


def test_a_real_message_with_a_skill_fits_both(monkeypatch):
    monkeypatch.setenv("SKILLASK_REGISTRY", str(Path(__file__).parents[2] / "registry" / "skills"))
    text = in_page.message("An online shop for my pottery", [{"question": "Who buys?", "answer": "Neighbours"}] * 8, "online-shop")
    for scheme, where in (("claude", "app"), ("claude-cli", "terminal")):
        links = setup(monkeypatch, scheme)
        assert to_claude.send(text) == {"where": where, "filled": True}
        assert parse_qs(urlsplit(links[0]).query)["q"] == [text]


@pytest.mark.parametrize("text", ["a" * 14_337, "🙂" * 7_169, "न" * 5_000])
def test_a_message_that_is_too_long_is_never_cut(monkeypatch, text):
    links = setup(monkeypatch, "claude")
    assert to_claude.send(text) == {"where": "app", "filled": False}
    assert links == ["claude://code/new"]


def test_the_longest_message(monkeypatch):
    links = setup(monkeypatch, "claude")
    assert to_claude.send("a" * 14_336)["filled"] and len(links[0]) < to_claude.MOST_LINK
    links = setup(monkeypatch, "claude-cli")
    assert to_claude.send("a" * 5_000)["filled"] and not to_claude.send("a" * 5_001)["filled"]


def test_no_claude(monkeypatch):
    links = setup(monkeypatch)
    assert to_claude.send("x") == {"where": "", "filled": False} and links == []

    def refuse(_):
        raise OSError("blocked")

    setup(monkeypatch, "claude")
    monkeypatch.setattr(to_claude, "_start", refuse)
    assert to_claude.send("x") == {"where": "", "filled": False}


def test_an_unknown_kind_of_link_is_not_found():
    assert to_claude._opens("no-such-thing-skillask") is False


def test_the_terminal_helps_when_the_app_does_not_open(monkeypatch):
    setup(monkeypatch, "claude", "claude-cli")
    links = []

    def only_the_terminal(link):
        if link.startswith("claude:"):
            raise OSError("blocked")
        links.append(link)

    monkeypatch.setattr(to_claude, "_start", only_the_terminal)
    assert to_claude.send("x") == {"where": "terminal", "filled": True} and links == ["claude-cli://open?q=x"]
