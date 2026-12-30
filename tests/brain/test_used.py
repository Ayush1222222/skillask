"""`skillask used`: what is written down about a job, and what must never be."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from skillask import cli, gate as gates, github_skills, must_ask, used

SITE = "Build me a website for my bakery with an order form. " + "The back door code is hidden far in this text. " * 3
FOUND = [{"key": "github-1", "name": "<script>alert(1)</script>\x1b[31m", "about": "Nice pages.", "repo": "a/b", "url": "https://github.com/a/b", "stars": 5,
          "licence": "MIT", "removed": 0, "text": "SECRET SKILL TEXT"},
         {"key": "github-2", "name": "other", "about": "", "repo": "c/d", "url": "javascript:alert(2)", "stars": 1, "licence": "MIT", "removed": 0, "text": "SECRET SKILL TEXT"}]


@pytest.fixture(autouse=True)
def log(monkeypatch, tmp_path):
    monkeypatch.setenv("SKILLASK_LOG_DIR", str(tmp_path / "log"))
    monkeypatch.setenv("SKILLASK_REGISTRY", str(Path(__file__).parents[2] / "registry" / "skills"))
    monkeypatch.setattr(github_skills, "find", lambda *_: FOUND)
    monkeypatch.setattr(used, "here", {})
    return tmp_path / "log" / used.FILE


def answered(source, request=SITE):
    gate = gates.Gate()
    job = gate.start(request, "build")["job"]
    gate.job(job).nudged = True
    asked = gate.ask(job, "bold-full-build", ["bakery", "website"])
    gate.answer(job, {q["id"]: source if q["id"] == must_ask.SOURCE else "MY PRIVATE ANSWER" for q in asked["questions"]})
    return gate, job


def test_our_own_skill_is_written_down_once(log):
    gate, job = answered("Use SkillAsk's bold-full-build")
    gate.finish(job)
    assert "bold-full-build" in gate.finish(job)["next"]
    assert len(log.read_text("utf-8").splitlines()) == 2
    [got] = used.jobs()
    assert got["what"] == "given" and got["skill"]["name"] == "bold-full-build" and got["skill"]["from"] == "SkillAsk's library"
    assert "bold-full-build" in [s["name"] for s in got["found"]]


def test_a_github_skill_and_the_ones_not_taken(log):
    gate, job = answered("Search GitHub for one")
    gate.finish(job)
    assert not log.exists()  # nothing is decided yet
    gate.finish(job, "github-1")
    [got] = used.jobs()
    assert got["skill"]["from"] == "a/b on GitHub" and got["skill"]["stars"] == 5
    assert "other" in [s["name"] for s in got["found"]]


def test_answers_skill_text_and_the_rest_of_the_request_are_not_kept(log):
    gate, job = answered("Search GitHub for one")
    gate.finish(job)
    gate.finish(job, "github-1")
    page = used.write_page().read_text("utf-8")
    for text in (log.read_text("utf-8"), page):
        assert "PRIVATE" not in text and "SECRET" not in text and SITE.strip() not in text
    assert len(used.jobs()[0]["asked"]) <= used.MAX_ASKED


def test_names_from_strangers_are_only_text(log):
    gate, job = answered("Search GitHub for one")
    gate.finish(job)
    gate.finish(job, "github-1")
    page = used.as_page(used.jobs())
    assert "<script" not in page and "&lt;script&gt;" in page and 'href="javascript' not in page and 'href="https://github.com/a/b"' in page
    assert "\x1b" not in used.as_text(used.jobs()) and "\x1b" not in page


@pytest.mark.parametrize(("source", "pick", "words"), [("No skill", "", "without a skill"), ("Search GitHub for one", "none", "chose none")])
def test_no_skill_says_why(source, pick, words):
    gate, job = answered(source)
    gate.finish(job)
    if pick:
        gate.finish(job, pick)
    [got] = used.jobs()
    assert got["skill"] is None and words in used.sentence(got) and "No skill" in used.as_text([got])


def test_small_and_closed_jobs():
    gate, job = answered("No skill")
    gate.closed(job)
    gate.start("Rename foo to bar in stats.ts", "change")
    assert [j["what"] for j in used.jobs()] == ["small", "stopped"]


def test_a_job_works_when_nothing_can_be_written(monkeypatch, tmp_path):
    (tmp_path / "file").write_text("x")
    monkeypatch.setenv("SKILLASK_LOG_DIR", str(tmp_path / "file" / "log"))
    gate, job = answered("Use SkillAsk's bold-full-build")
    assert gate.finish(job)["status"] == "ready" and used.jobs() == [] and job in used.here


def test_it_can_be_off_and_deleted(log, monkeypatch, capsys):
    used.note("a", "x", used.NONE)
    log.open("a", encoding="utf-8").write("broken\n[]\n{\"job\": 1}\n")
    assert len(used.jobs()) == 1
    assert cli.main(["used", "--json"]) == 0 and json.loads(capsys.readouterr().out)[0]["job"] == "a"
    monkeypatch.setenv("SKILLASK_HISTORY", "off")
    used.note("b", "x", used.NONE)
    assert len(used.jobs()) == 1
    assert cli.main(["used", "--clear"]) == 0 and not log.exists()
    assert cli.main(["used"]) == 0 and "Nothing yet" in capsys.readouterr().out
    assert "Nothing yet" in used.as_page([])


def test_every_copy_uses_the_same_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("SKILLASK_LOG_DIR")
    assert used.folder() == tmp_path / "home" / "logs"
    monkeypatch.delenv("SKILLASK_HOME")
    monkeypatch.setattr(used.paths, "setting", lambda _: "")
    assert used.folder() == Path.home() / ".skillask" / "logs"
