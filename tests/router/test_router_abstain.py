"""False picks seen in real sessions, and the genuine requests that stopping them must not break."""
from __future__ import annotations

import time

import pytest

from router import route
from router.intent import strip_envelopes

NOTICE = ("<task-notification>\n<task-id>b1</task-id>\n<output-file>C:\\tmp\\b1.output</output-file>\n<summary>Background command "
          "\"run the pytest suite against the Flask login endpoint\" completed (exit code 0)</summary>\n" + "<result>pytest cases for the login endpoint</result>\n" * 30
          + "</task-notification>")
ASK = "cover utils/dates.py with pytest cases"


@pytest.mark.parametrize("prompt", [
    NOTICE,
    NOTICE + "\n" + NOTICE,
    "<system-reminder>write pytest cases for the parser</system-reminder>",
    "<local-command-stdout>draft a commit message for the staged change</local-command-stdout>",
    "[Request interrupted by user]",
    "[Request interrupted by user for tool use]",
    "This session is being continued from a previous conversation that ran out of context. Next: write pytest cases for utils/dates.py.",
])
def test_text_the_user_did_not_type_selects_nothing(registry, empty_dir, prompt):
    assert len(NOTICE) > 800
    result = route(prompt, empty_dir)
    assert (result.selected_skills, result.decided_by) == ([], "prefilter"), result.reason


@pytest.mark.parametrize("prompt", [NOTICE + "\n" + ASK, ASK + "\n" + NOTICE, "[Request interrupted by user]\n" + ASK])
def test_a_request_next_to_a_notice_still_routes(registry, empty_dir, prompt):
    assert route(prompt, empty_dir).selected_skills == ["pytest-coach"]


@pytest.mark.parametrize("text", [
    "why does <TaskList items={rows}><Row /></TaskList> rerender?",
    "<task-notifications>mine</task-notifications>",
    "what does <system-reminder> mean",
    "<command-args>fix the login endpoint</command-args>",
    '<pasted_content id="1">\nour docker image is 2 GB\n</pasted_content>',
])
def test_pasted_markup_is_kept(text):
    assert strip_envelopes(text) == text


def test_many_unclosed_tags_stay_fast():
    started = time.perf_counter()
    strip_envelopes("<system-reminder>" * 60_000)
    strip_envelopes("<task-notificationx" * 60_000)
    assert time.perf_counter() - started < 1


@pytest.mark.parametrize("prompt", [
    "yesterday the driving instructor said my endpoint was wrong, so i parked near the river and walked home in heavy rain",
    "the pricing at that restaurant was wild, we shared soup, bread and olives and still paid ninety pounds",
    "my horse was slow at the race, the query from the vet about hay and water annoyed grandma and the farmer",
])
def test_one_passing_word_in_a_long_message_is_not_enough(registry, empty_dir, prompt):
    assert route(prompt, empty_dir).selected_skills == []


@pytest.mark.parametrize("prompt,skill", [
    ("write pytest tests", "pytest-coach"),
    ("shrink our docker image", "container-slim"),
    ("draft a commit message", "commit-notes"),
])
def test_short_requests_with_few_words_still_route(registry, empty_dir, prompt, skill):
    assert route(prompt, empty_dir).selected_skills == [skill]
