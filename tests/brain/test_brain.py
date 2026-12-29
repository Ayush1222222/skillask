from __future__ import annotations

import json

import pytest

from skillgate import brain, brain_cli, cli


def question(text="Who reads it?", options=("Option 1", "Option 2"), topic="people", several=False):
    return {"question": text, "topic": topic, "several": several, "options": list(options)}


def thought(*questions, skill="none"):
    return {"questions": list(questions),
            "brief": {"goal": "Do it.", "must": ["A"], "assumptions": ["B"], "skill": skill, "skill_reason": "It fits."}}


@pytest.fixture
def model(monkeypatch, tmp_path):
    monkeypatch.setenv("SKILLGATE_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("SKILLGATE_PROVIDER", "claude-code")
    seen, replies = [], []

    def fake(system, message, schema, *_):
        seen.append(json.loads(message))
        return replies.pop(0), {"seconds": 0}

    monkeypatch.setattr(brain, "ask_model", fake)
    return seen, replies


def test_useless_questions_are_dropped():
    kept = brain.usable([question("Good?"), question("Good? "), question("No choice?", ("One",)), question("Same?", ("Yes", " yes ")),
                         question("Asked  before?")], [{"question": "asked before?", "answer": "You decide"}])
    assert [k["question"] for k in kept] == ["Good?"]


def test_at_most_four_questions_with_four_options():
    kept = brain.usable([question(f"Q{n}?", tuple("abcdef")) for n in range(6)], [])
    assert len(kept) == 4 and all(k["options"] == ["a", "b", "c", "d"] for k in kept)


def test_asking_ends_after_two_rounds(model):
    _, replies = model
    replies += [thought(question()) for _ in range(3)]
    assert [brain.think({"request": "x", "round": n})["step"] for n in range(3)] == ["ask", "ask", "go"]


def test_only_the_start_of_named_data_files_is_sent(tmp_path):
    from skillgate import brain_cli
    (tmp_path / "sales.csv").write_text("a,b\n1,2\n3,4\nPRIVATE,5\n")
    (tmp_path / "other.csv").write_text("NOT NAMED\n")
    (tmp_path / "api_key.txt").write_text("HIDDEN\n")
    (tmp_path / "orders").mkdir()
    (tmp_path / "orders" / "o1.json").write_text('{"customer": "x"}')
    facts = brain_cli.files_in(tmp_path, "Read sales.csv, api_key.txt and the folder orders.")
    assert "sales.csv begins: a,b / 1,2 / 3,4" in facts and '{"customer": "x"}' in facts
    assert not any(word in facts for word in ("PRIVATE", "NOT NAMED", "HIDDEN"))


def test_unknown_skill_becomes_none(model):
    _, replies = model
    replies += [thought(skill="made-up"), thought(skill="real")]
    assert brain.think({"request": "x", "skills": [{"id": "real"}]})["brief"]["skill"] == "none"
    assert brain.think({"request": "x", "skills": [{"id": "real"}]})["brief"]["skill"] == "real"


def test_empty_request_is_refused():
    with pytest.raises(brain.BrainError):
        brain.think({"request": " "})


def test_no_api_key_or_session_setting_reaches_the_call(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDECODE", "SKILLGATE_MODE"):
        monkeypatch.setenv(name, "x")
    env = brain.plan_env()
    assert not [k for k in env if k.startswith(("ANTHROPIC", "SKILLGATE")) or k in {"CLAUDECODE", "CLAUDE_CODE_USE_BEDROCK"}]


@pytest.mark.parametrize("typed, expected", [
    ("", "You decide"), ("2", "Bold"), ("1 2", "Calm; Bold"), ("1,1", "Calm"), ("3", "3"), ("0", "0"), ("purple please", "purple please"), ("2 weeks", "2 weeks"),
])
def test_reading_answers(typed, expected):
    assert brain_cli.read_answer(typed, ["Calm", "Bold"]) == expected


def test_talk_passes_answers_on_and_remembers_taste_only(model, tmp_path):
    seen, replies = model
    replies += [thought(question("Which look?", topic="Taste"), question("Who reads it?")), thought()]
    typed, shown = iter(["2", ""]), []
    got = brain_cli.talk("Make a page", str(tmp_path), lambda _: next(typed), shown.append)
    assert seen[1]["questions_and_answers"] == [{"question": "Which look?", "answer": "Option 2"}, {"question": "Who reads it?", "answer": "You decide"}]
    assert brain_cli.taste() == [{"question": "Which look?", "answer": "Option 2"}]
    assert got["message"] == "Make a page\n\nMore about what I need:\n- Which look? Option 2"  # no guesses, no skipped questions
    assert "  - B" in shown


def test_one_round_for_programs(model, tmp_path, capsys):
    _, replies = model
    replies.append(thought(question()))
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"request": "x"}), encoding="utf-8")
    assert cli.main(["think", "--state", str(state)]) == 0
    assert json.loads(capsys.readouterr().out)["step"] == "ask"


def test_bad_state_is_a_plain_error(tmp_path, capsys):
    state = tmp_path / "state.json"
    state.write_text("not json", encoding="utf-8")
    assert cli.main(["think", "--state", str(state)]) == 1
    assert capsys.readouterr().err.startswith("skillgate: ")


def test_catalogue_is_complete():
    skills = brain_cli.catalogue()
    assert len({s["id"] for s in skills}) == len(skills) > 20
    assert all(s["about"] and s["record"] and s["source"] for s in skills)
