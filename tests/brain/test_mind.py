"""The order of thinking: decisions, confidence, deeper questions, then route or construct. The model is played by the test."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from skillask import brain, decide, in_page, library, mind

ROOT = Path(__file__).resolve().parents[2]
RENT = "a tool that splits the rent fairly between roommates"
FIVE = ["What makes a split fair", "What happens when somebody moves out", "Who may change the numbers", "Which other bills count", "How it treats guests who stay long"]


@pytest.fixture(autouse=True)
def _own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SKILLASK_HOME", str(tmp_path))
    monkeypatch.setenv("SKILLASK_REGISTRY", str(ROOT / "registry/skills"))


def understood(size="new", said=("",) * 5) -> str:
    return json.dumps({"size": size, "language": "English", "thing": "A rent calculator.", "decisions": [{"decision": d, "said": s} for d, s in zip(FIVE, said, strict=True)],
                       "search": ["fair division", "shared expenses", "rent calculator"]})


def asks(question: str, opened: str = "", options=("One way", "Another way", "A third way")) -> str:
    return json.dumps({"opened": opened, "question": question, "options": list(options)})


def start(**given) -> mind.State:
    return mind.heard(mind.begin(RENT), understood(**given))


def test_the_heaviest_decision_is_asked_first_and_confidence_rises():
    s = start()
    assert s["confidence"] == 0 and FIVE[0] in s["call"]["messages"][-1]["content"]
    seen = []
    for question in ("By room or equal?", "Who pays after a move?", "May everybody edit amounts?", "Does electricity count too?"):
        s = mind.heard(s, asks(question))
        assert s["ask"]["question"] == question and not s["call"]
        s = mind.answered(s, "One way")
        seen.append(s["confidence"])
    assert seen == [0.33, 0.58, 0.75, 0.92] and s["phase"] == "choose" and len(s["asked"]) == 4


def test_an_answer_can_open_a_deeper_decision_and_confidence_falls():
    s = mind.answered(mind.heard(start(), asks("By room or equal?")), "By income")
    s = mind.heard(s, asks("Whose income counts when it changes monthly?", opened="Income that changes every month"))
    assert s["decisions"][-1] == {"what": "Income that changes every month", "weight": 2.0, "settled": False, "from": 0, "depth": 1}
    assert s["confidence"] == round(4 / 14, 2) < 0.33 and s["ask"]["node"] == 5


def test_going_deeper_always_ends():
    s, n = start(), 0
    while s["phase"] == "ask":
        n += 1
        s = mind.heard(s, asks(f"Question {'abcdefghijkl'[n]}{n} about zebra{n}?", opened=f"Opened topic{n} number{n}"))
        s = mind.answered(s, "One way")
    assert s["phase"] == "choose" and n <= mind.MOST and max(d["depth"] for d in s["decisions"]) <= mind.DEEPEST


def test_what_the_request_already_says_is_not_asked():
    s = start(said=("splits the rent fairly", "", "", "", ""))
    assert s["decisions"][0]["settled"] and s["confidence"] == 0.33 and FIVE[1] in s["call"]["messages"][-1]["content"]
    assert not start(said=("by income of last year", "", "", "", ""))["decisions"][0]["settled"]  # words that aren't in the request


def test_a_bad_question_is_sent_back_once_and_then_left():
    s = mind.heard(start(), asks("Which database do you want?"))
    assert not s["ask"] and "Which database" in s["call"]["messages"][-1]["content"]
    s = mind.heard(s, "no JSON at all")
    assert s["decisions"][0]["settled"] and FIVE[1] in s["call"]["messages"][-1]["content"]


@pytest.mark.parametrize(("question", "why"), [("Which framework should it use?", "technology"), ("How warm may it get before it wakes you?", "examples"), ("", "not a question")])
def test_questions_that_are_refused(question, why):
    assert why in decide.read_question(asks(question), RENT, [])["why"]


def test_a_short_list_of_decisions_is_filled_up():
    few = json.loads(understood()) | {"decisions": [{"decision": FIVE[0], "said": ""}]}
    s = mind.heard(mind.begin(RENT), json.dumps(few))
    assert [d["what"] for d in s["decisions"]] == [FIVE[0], *mind.SIDES[:3]]


def test_a_decision_copied_from_the_instructions_is_dropped():
    copied = "the meaning of the key word of the request"
    assert copied in decide.understand(RENT)["messages"][0]["content"]
    few = json.loads(understood()) | {"decisions": [{"decision": copied, "said": ""}]}
    assert not decide.read_understand(json.dumps(few), RENT)["decisions"]


def test_you_decide_settles_too():
    assert mind.answered(mind.heard(start(), asks("By room or equal?")), "")["asked"][0]["answer"] == brain.YOU_DECIDE


def _choice(pick: int, fit: str, same: bool = True) -> str:
    return json.dumps({"need": "sharing costs", "same": same, "pick": pick, "why": "It covers it.", "fit": fit})


def _page(**more) -> str:
    return json.dumps({"name": "Fair rent", "about": "Use it to split rent.", "must": ["Shares add up to the rent."], "steps": ["Write the split first."], "mistakes": ["Rounding loses a cent."], "checks": ["Three people share 1000: 333.34, 333.33, 333.33."]} | more)


def test_a_skill_that_fits_is_routed():
    s = mind.heard(mind.enough(start()), _choice(1, "made for this job"))
    assert s["phase"] == "done" and s["skill"] == {"how": "route", "id": s["found"][0]["id"]}


@pytest.mark.parametrize("choice", [_choice(1, "only related"), _choice(1, "made for this job", same=False), _choice(0, "made for this job"), "nonsense"])
def test_otherwise_one_is_constructed_and_goes_in_the_message(choice):
    s = mind.heard(mind.heard(mind.enough(start()), choice), _page())
    assert s["phase"] == "done" and s["skill"]["how"] == "construct" and s["skill"]["text"].startswith("---\nname: fair-rent\n")
    text = in_page.message(RENT, [{"question": "By room?", "answer": "Yes"}], "", s["skill"])
    assert "Shares add up to the rent." in text and "not tested" in text and in_page.START in text


def test_a_page_without_rules_is_no_skill():
    s = mind.heard(mind.heard(mind.enough(start()), "nonsense"), _page(must=[]))
    assert s["phase"] == "done" and s["skill"] is None


def test_a_state_is_plain_data_and_bad_answers_never_break_it():
    for text in ("", "[]", '{"decisions": 5}', '{"decisions": [5, {"decision": 7}]}', "{" * 5000):
        s = mind.heard(mind.begin(RENT), text)
        assert json.loads(json.dumps(s)) == s and s["decisions"] and s["call"]


def test_the_library_has_sources_and_finds_the_shop_skill_for_two_words():
    assert len(library.every()) > 400 and len({s["id"] for s in library.every()}) == len(library.every())
    assert all(s["raw"].startswith("https://raw.githubusercontent.com/") and s["licence"] in ("MIT", "Apache-2.0") for s in library.every() if s["repo"] != library.OWN)
    assert in_page.look("e commerce website")[0]["id"] == "online-shop"


def test_answers_that_were_glued_to_the_question_are_cut_off():
    options = ["Local neighbors", "People far away"]
    for said, kept in (("Who are your customers? / Local neighbors / People far away", "Who are your customers?"), ("Who buys? And who looks?", "Who buys? And who looks?")):
        got = decide.read_question(json.dumps({"question": said, "options": options, "opened": ""}), "a pottery shop", [])
        assert got["question"] == kept and got["options"] == options


def test_the_reason_never_names_a_number_in_a_list_that_nobody_sees():
    got = decide.read_choose(json.dumps({"pick": 1, "same": True, "fit": "made for this job", "why": "Skill 1 covers the shop."}), [{"id": "online-shop"}])
    assert got["why"] == "This skill covers the shop."
