"""What gets selected, and above all what does not. Prompts were written for these fixtures."""
from __future__ import annotations

import pytest
from router_fixtures import SKILLS, write_skill

from router import RouterConfig, route
from router.engine import build_index

EXPECTED = [
    ("Our orders listing takes nine seconds, I suspect Postgres is scanning the whole table", "query-tuning"),
    ("this SELECT with three joins is slow, can you optimise it", "query-tuning"),
    ("typing in the search box is laggy because every row of the React table rerenders", "react-render-tuning"),
    ("put JWT login in front of the Flask orders endpoint", "api-guardrails"),
    ("the signup route accepts any payload, validate the request input", "api-guardrails"),
    ("I need a landing page for a coffee subscription", "visual-polish"),
    ("build a pricing page", "visual-polish"),
    ("cover utils/dates.py with pytest cases", "pytest-coach"),
    ("our docker image is 2 GB, shrink it", "container-slim"),
    ("draft a commit message for what I have staged", "commit-notes"),
]
NOTHING = [
    "What is 17 * 24?", "thanks", "thanks, that works great!", "who wrote Hamlet?", "what's the capital of France", "hi", "ok go ahead",
    "yes please", "tell me a joke", "how do people usually react to bad news?", "what time is it in Tokyo", "write a haiku about autumn",
    "continue", "explain that again more simply", "is a tomato a fruit?", "translate good morning into Spanish", "42", "???",
    "What's the plural of index?", "who won the world cup in 1998",
]


@pytest.fixture(autouse=True)
def built_index(request):
    """These tests are about decisions. On a busy computer a first index can take longer than route() waits for it."""
    if "registry" in request.fixturenames:
        assert build_index(request.getfixturevalue("registry"))["complete"]


@pytest.mark.parametrize("prompt,skill", EXPECTED)
def test_paraphrase_routes_in_a_fresh_folder(registry, empty_dir, prompt, skill):
    result = route(prompt, empty_dir)
    assert result.selected_skills == [skill], (result.reason, result.candidates)
    assert result.decided_by == "deterministic"
    assert result.injected_tokens > 0 and result.tokens_saved > result.injected_tokens


@pytest.mark.parametrize("prompt", NOTHING)
def test_unrelated_prompts_select_nothing(registry, react_dir, prompt):
    result = route(prompt, react_dir)
    assert result.selected_skills == [], (result.reason, result.candidates)
    assert result.injected_tokens == 0


@pytest.mark.parametrize("prompt", ["write some code", "help with my app", "make it better", "fix this bug"])
def test_vague_requests_do_not_feed_a_generic_skill(registry, empty_dir, prompt):
    assert route(prompt, empty_dir).selected_skills == []


def test_generic_skills_never_win_a_specific_prompt(registry, react_dir):
    generic = {k for k, v in SKILLS.items() if v.get("kind") == "distractor"}
    for prompt, _ in EXPECTED:
        assert not generic & set(route(prompt, react_dir).selected_skills), prompt


def test_kind_label_is_never_used(tmp_path, registry, empty_dir):
    before = [route(p, empty_dir).candidates for p, _ in EXPECTED]
    flipped = tmp_path / "flipped"
    for skill_id, fields in SKILLS.items():
        kind = "skill" if fields.get("kind") == "distractor" else "distractor"
        write_skill(flipped, skill_id, **{**fields, "kind": kind})
    assert [route(p, empty_dir, registry_dir=flipped).candidates for p, _ in EXPECTED] == before


def test_negative_trigger_lowers_the_score_and_never_raises_it(tmp_path, empty_dir):
    base = dict(description="Tune slow pages.", triggers_positive=["speed up a slow checkout page"])
    write_skill(tmp_path / "a", "page-speed", **base)
    write_skill(tmp_path / "b", "page-speed", **base, triggers_negative=["Do NOT route here if the project uses Vue components"])

    def score(folder, prompt):
        return route(prompt, empty_dir, registry_dir=tmp_path / folder).candidates[0]["score"]

    assert score("b", "speed up the slow checkout in Vue") < score("a", "speed up the slow checkout in Vue")
    assert score("b", "speed up the slow checkout") == score("a", "speed up the slow checkout")
    assert route("Vue components", empty_dir, registry_dir=tmp_path / "b").candidates == []


def test_negated_words_in_the_prompt_do_not_count(registry, empty_dir):
    result = route("write a dockerfile, don't touch the react components", empty_dir)
    assert result.selected_skills == ["container-slim"]


def test_workspace_mismatch_gates_weak_evidence_but_not_an_explicit_stack(registry, tmp_path):
    folder = tmp_path / "rustproj"
    folder.mkdir()
    (folder / "Cargo.toml").write_text("[package]", encoding="utf-8")
    weak = route("the list is slow", folder)
    assert weak.selected_skills == []
    assert route("my react list is slow, stop the rerenders", folder).selected_skills == ["react-render-tuning"]


def test_workspace_alone_never_creates_evidence(registry, react_dir):
    assert route("good morning", react_dir).candidates == []


def test_file_named_in_the_prompt_supports_a_skill(registry, empty_dir):
    plain = route("tidy the layer caching", empty_dir).candidates[0]["score"]
    named = route("tidy the layer caching in Dockerfile", empty_dir)
    assert named.selected_skills == ["container-slim"] and named.candidates[0]["score"] > plain


def test_two_skills_only_for_two_different_jobs(registry, empty_dir):
    both = route("write pytest tests for the parser function and also shrink the docker image with a multi-stage docker build", empty_dir)
    assert set(both.selected_skills) == {"pytest-coach", "container-slim"}
    for prompt, _ in EXPECTED:
        assert len(route(prompt, empty_dir).selected_skills) <= 1


def test_naming_a_skill_selects_it(registry, empty_dir):
    assert route("use the commit-notes skill", empty_dir).selected_skills == ["commit-notes"]
    assert route("edit registry/skills/commit-notes.md", empty_dir).selected_skills == []
    assert route("don't use commit-notes", empty_dir).selected_skills == []
    assert route("use the no-such-skill skill", empty_dir).selected_skills == []


def test_typos_are_tolerated(registry, empty_dir):
    assert route("optimze the databse query plan for this postgres report", empty_dir).selected_skills == ["query-tuning"]


def test_threshold_is_configurable(registry, empty_dir, monkeypatch):
    monkeypatch.setenv("SKILLGATE_THRESHOLD", "0.99")
    assert route("build a pricing page", empty_dir).selected_skills == []


def test_scores_do_not_depend_on_registry_size(registry, empty_dir):
    before = route("our docker image is 2 GB, shrink it", empty_dir)
    for i in range(300):
        write_skill(registry, f"filler-{i}", triggers_positive=[f"prepare quarterly ledger {i}", "reconcile invoices"], description="Accounting.")
    after = route("our docker image is 2 GB, shrink it", empty_dir)
    assert after.selected_skills == before.selected_skills and after.candidates[0] == before.candidates[0]


def test_config_object_is_accepted(registry, empty_dir):
    config = RouterConfig.from_env()
    config.threshold = 0.99
    assert route("build a pricing page", empty_dir, config=config).selected_skills == []


# New kinds of files in a project that has none yet: (project file, prompt, expected skill).
CREATE_IN_MISMATCHED_REPO = [
    ("pyproject.toml", "make a landing page for our bakery newsletter", "visual-polish"),
    ("Cargo.toml", "design a dashboard for sensor readings", "visual-polish"),
    ("go.mod", "create a hero section for the docs site", "visual-polish"),
    ("index.html", "write a Dockerfile for this", "container-slim"),
    ("Cargo.toml", "containerize it with a multi-stage docker build", "container-slim"),
    ("main.tf", "add JWT authentication to a new REST endpoint", "api-guardrails"),
    ("index.html", "write pytest tests for the price calculator", "pytest-coach"),
    ("pyproject.toml", "add a database index for the slow orders query", "query-tuning"),
    ("pom.xml", "speed up the React list, it rerenders on each keypress", "react-render-tuning"),
]


@pytest.fixture
def repo(tmp_path):
    def make(marker):
        folder = tmp_path / "mismatched"
        folder.mkdir(exist_ok=True)
        (folder / marker).write_text("", encoding="utf-8")
        return folder

    return make


@pytest.mark.parametrize("marker,prompt,skill", CREATE_IN_MISMATCHED_REPO)
def test_missing_file_types_do_not_block_a_clear_request(registry, repo, marker, prompt, skill):
    result = route(prompt, repo(marker))
    assert result.selected_skills == [skill], (result.reason, result.candidates)


@pytest.mark.parametrize("marker", ["pyproject.toml", "Cargo.toml", "main.tf"])
def test_unrelated_prompts_still_select_nothing_in_a_mismatched_repo(registry, repo, marker):
    folder = repo(marker)
    vague = ["write some code", "add a feature", "build something cool", "write a limerick about cheese", "design a birthday card for my aunt",
             "add 14 and 9", "draft an apology to my landlord"]
    for prompt in NOTHING + vague:
        result = route(prompt, folder)
        assert result.selected_skills == [], (prompt, result.reason, result.candidates)


def test_file_types_break_a_tie(tmp_path, repo):
    folder = tmp_path / "two"
    for skill_id, signal in (("alpha-kiln", "*.vue"), ("beta-kiln", "Cargo.toml")):
        write_skill(folder, skill_id, triggers_positive=["build a kiln controller"], description="Kilns.", file_signals=[signal])
    assert route("build a kiln controller", repo("Cargo.toml"), registry_dir=folder).candidates[0]["id"] == "beta-kiln"


@pytest.mark.parametrize("prompt", [
    "good job on the docker image, thanks", "thanks for fixing the postgres query", "nice work on that landing page!", "the pricing page looks great now",
    "thank you, the react table works perfectly", "Great job with the pytest fixtures. Cheers",
])
def test_praise_for_finished_work_is_not_a_request(registry, react_dir, prompt):
    assert route(prompt, react_dir).selected_skills == []


@pytest.mark.parametrize("prompt,skill", [
    ("thanks, now shrink the docker image", "container-slim"),
    ("Nice work! Next, design a landing page for the app", "visual-polish"),
    ("shrink our docker image, thanks", "container-slim"),
    ("please optimize this slow sql query thanks", "query-tuning"),
    ("thanks but the react list still rerenders too often", "react-render-tuning"),
])
def test_praise_next_to_a_request_does_not_hide_it(registry, empty_dir, prompt, skill):
    assert route(prompt, empty_dir).selected_skills == [skill]


def test_spelling_correction_leaves_real_words_alone(tmp_path, empty_dir):
    write_skill(tmp_path / "r", "one", triggers_positive=["design an interface", "trace a statement"], description="x")
    for prompt in ("our internal tool", "the settlement report", "an external interval"):
        assert route(prompt, empty_dir, registry_dir=tmp_path / "r").candidates == []
