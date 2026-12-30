"""The code that the website runs in the visitor's browser. Here it runs in normal Python, which gives the same answers."""

from __future__ import annotations

import importlib.util
import json
import re
import zipfile
from pathlib import Path

import pytest

from skillask import brain, github_skills, in_page
from skillask.shortlist import shortlist

ROOT = Path(__file__).resolve().parents[2]
ASK = "Build me a website for my bakery with an order form"


@pytest.fixture(autouse=True)
def _own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SKILLASK_HOME", str(tmp_path))
    monkeypatch.setenv("SKILLASK_REGISTRY", str(ROOT / "registry/skills"))
    in_page._found.clear()


def test_it_finds_what_the_installed_version_finds():
    got = in_page.look(ASK)
    assert {k: v for k, v in got.items() if k != "words"} == shortlist(ASK)
    assert json.loads(json.dumps(got)) == got


def test_the_first_guess_at_search_words_is_short_and_plain():
    words = in_page.look("Fix /home/me/secret.py and mail bob@example.com about the bakery")["words"]
    assert len(words) <= 3 and all(re.fullmatch(r"[a-z][a-z0-9+#.-]+", w) for w in words)


def _github(url: str) -> dict:
    if "/search/repositories" in url:
        text = json.dumps({"items": [{"full_name": "ann/skills", "stargazers_count": 7, "default_branch": "main", "license": {"spdx_id": "MIT"}}]})
    elif "/git/trees/" in url:
        text = json.dumps({"tree": [{"path": "bakery/SKILL.md", "type": "blob", "size": 90}]})
    else:
        text = "---\nname: bakery\ndescription: Bakery order pages\n---\n# Bakery\nShow the bread first."
    return {"status": 200, "text": text}


def _search(words: str, answer=_github) -> dict:
    pages: dict = {}
    for _ in range(6):
        got = in_page.search(words, pages)
        if "need" not in got:
            return got
        assert got["need"] and all(github_skills._allowed(u) for u in got["need"])
        pages |= {u: answer(u) for u in got["need"]}
    raise AssertionError("the search never ends")


def test_a_github_search_names_the_pages_it_needs_and_then_gives_the_skill():
    found = _search("bakery")["found"]
    assert [s["name"] for s in found] == ["bakery"] and "text" not in found[0]
    text = in_page.message(ASK, [], found[0]["url"])
    assert "Show the bread first." in text and "A stranger wrote this skill" in text and found[0]["url"] in text and "licence: MIT" in text


def test_a_search_says_why_it_gave_nothing():
    github_limit = _search("limited", lambda url: {"status": 403, "text": ""})
    assert github_limit == {"problem": github_skills.LIMIT}
    assert "reached" in _search("offline", lambda url: {"status": 0, "text": ""})["problem"]
    assert "words" in in_page.search("?? /etc/passwd", {})["problem"]


def test_the_message_starts_with_the_persons_own_words():
    answers = [{"question": "How often?", "answer": "Every day"}]
    plain = brain.for_claude(ASK, answers)
    assert in_page.message(ASK, answers, "", False) == plain
    full = in_page.message(ASK, answers, in_page.look(ASK)["best"])
    assert full.startswith(plain) and in_page.MORE in full and full.rstrip().endswith("===== End of the skill =====")
    assert not re.search(r"^(triggers|verification):", full, re.M)


def test_the_website_gets_all_the_code_and_skills(tmp_path):
    spec = importlib.util.spec_from_file_location("site_engine", ROOT / "site/build/engine.py")
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    engine.app(tmp_path / "a.zip")
    engine.app(tmp_path / "b.zip")
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()
    names = set(zipfile.ZipFile(tmp_path / "a.zip").namelist())
    assert {f"skillask/_skills/{f.name}" for f in (ROOT / "registry/skills").glob("*.md")} <= names
    assert {"skillask/in_page.py", "skillask/must_ask.py", "router/engine.py"} <= names
    assert not [n for n in names if ".env" in n or not n.endswith((".py", ".json", ".md"))]
