"""Eval A harness. Routing is only exercised on a made-up registry; the real one is never scored here."""
import json
import math
import random
import subprocess
from collections import Counter

import bench_arms
import eval_common as common
import eval_library as library
import eval_routing as routing
import pytest

# --- fixtures ----------------------------------------------------------------------------------

FIXTURE_SKILLS = {
    "sourdough-care": ("skill", "Feed and rescue a sourdough starter.", ["feed the sourdough starter", "my starter smells of vinegar"]),
    "bicycle-repair": ("skill", "Fix punctures, brakes and gears on a bicycle.", ["fix a flat bicycle tyre", "the bicycle brakes squeal"]),
    "orchid-watering": ("skill", "Water and repot orchids.", ["how often to water an orchid", "repot the orchid"]),
    "kitchen-helper": ("distractor", "Helps with anything in the kitchen.", ["help me in the kitchen", "cook something"]),
}


@pytest.fixture
def registry(tmp_path):
    folder = tmp_path / "registry"
    folder.mkdir()
    for skill_id, (kind, description, triggers) in FIXTURE_SKILLS.items():
        front = {"id": skill_id, "name": skill_id.replace("-", " ").title(), "description": description, "kind": kind,
                 "triggers_positive": triggers, "triggers_negative": ["Do NOT route here if it is about something else."],
                 "file_signals": [], "verification_rules": []}
        (folder / f"{skill_id}.md").write_text(f"---\n{json.dumps(front)}\n---\n\nBody of {skill_id}.\n", encoding="utf-8")
    return folder


def mini_suite():
    return {"version": 1, "seed": common.SEED, "provenance": {},
            "routing": [
                {"id": "s1", "category": "single", "prompt": "the bicycle brakes squeal when I stop", "gold": ["bicycle-repair"]},
                {"id": "s2", "category": "multi", "prompt": "repot the orchid and feed the sourdough starter",
                 "gold": ["orchid-watering", "sourdough-care"]},
                {"id": "s3", "category": "hard_distractor", "prompt": "my sourdough starter smells of vinegar in the kitchen",
                 "gold": ["sourdough-care"], "lures": ["kitchen-helper"]},
                {"id": "s4", "category": "negative", "prompt": "what is seven times eight", "gold": []}],
            "stress": [{"id": "x1", "category": "single", "prompt": "fix a flat bicycle tyre please", "gold": ["bicycle-repair"]}],
            "e2e": [{"id": "e1", "routing_id": "s1", "kind": "edit", "prompt": "the bicycle brakes squeal when I stop",
                     "gold": ["bicycle-repair"], "seeds": {"a.txt": "x"}}]}


def full_suite(kinds):
    skills = [i for i, k in kinds.items() if k == "skill"]
    lure = next(i for i, k in kinds.items() if k == "distractor")
    routing_rows, stress = [], []

    def add(rows, prefix, category, gold, **extra):
        number = len(rows) + 1
        rows.append({"id": f"{prefix}{number}", "category": category, "prompt": f"{prefix} prompt {number}", "gold": gold, **extra})

    for i in range(12):
        add(routing_rows, "s", "single", [skills[i]])
    for i in range(6):
        add(routing_rows, "s", "multi", skills[i:i + 2])
    for i in range(6):
        add(routing_rows, "s", "hard_distractor", [skills[i]], lures=[lure])
    for _ in range(6):
        add(routing_rows, "s", "negative", [])
    for skill in skills * 3:
        add(stress, "x", "single", [skill])
    for i in range(14):
        add(stress, "x", "multi", skills[i:i + 2])
    for _ in range(20):
        add(stress, "x", "negative", [])
    sources = [*routing_rows[:8], *routing_rows[-4:]]
    e2e = [{"id": f"e{i}", "routing_id": r["id"], "prompt": r["prompt"], "gold": r["gold"],
            "kind": "negative" if not r["gold"] else "edit" if i < 2 else "build",
            "seeds": {"a.py": "x = 1\n"} if i < 2 else {}} for i, r in enumerate(sources)]
    return {"version": 1, "seed": common.SEED, "provenance": {}, "routing": routing_rows, "stress": stress, "e2e": e2e}


@pytest.fixture
def kinds():
    return {i: m.get("kind", "skill") for i, m in common.read_meta().items()}


# --- suite -------------------------------------------------------------------------------------

def test_a_correct_suite_passes(kinds):
    assert common.suite_problems(full_suite(kinds), kinds) == []


@pytest.mark.parametrize("change, message", [
    (lambda s: s["routing"].pop(), "routing has"),
    (lambda s: s["stress"].pop(), "stress has"),
    (lambda s: s["routing"][0].update(gold=["no-such-skill"]), "not in the registry"),
    (lambda s: s["routing"][0].update(gold=["web-helper"]), "a distractor"),
    (lambda s: s["routing"][12].update(gold=s["routing"][12]["gold"][:1]), "needs exactly 2 gold"),
    (lambda s: s["routing"][18].update(lures=[]), "at least 1 lure"),
    (lambda s: s["routing"][18].update(lures=["regex-safety"]), "not a registry distractor"),
    (lambda s: s["stress"][0].update(gold=s["stress"][1]["gold"]), "single prompts for"),
    (lambda s: s["e2e"][0].update(prompt="another text"), "prompt differs"),
    (lambda s: s["e2e"][0].update(gold=[]), "gold differs"),
    (lambda s: s["e2e"][0].update(seeds={}), "needs seed files"),
    (lambda s: s["e2e"][0].update(seeds={"../a": "x"}), "relative paths"),
    (lambda s: s["e2e"][1].update(kind="build"), "edit tasks"),
    (lambda s: s["routing"][1].update(id="s1"), "used twice"),
    (lambda s: s["routing"][1].update(prompt="S prompt 1!"), "same prompt"),
    (lambda s: s.update(seed=1), "seed must be"),
])
def test_suite_rules_are_enforced(kinds, change, message):
    suite = full_suite(kinds)
    change(suite)
    assert any(message in p for p in common.suite_problems(suite, kinds))


def test_malformed_suites_are_reported_not_raised(kinds):
    assert common.suite_problems([], kinds)
    assert common.suite_problems({"routing": [3], "stress": None, "e2e": [{}]}, kinds)
    assert common.suite_problems({"routing": [{"id": 1, "gold": "x"}], "stress": [], "e2e": []}, kinds)


# --- freeze ------------------------------------------------------------------------------------

def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=root, check=True,
                   capture_output=True, timeout=30)


@pytest.fixture
def frozen_repo(tmp_path, registry):
    root = tmp_path / "repo"
    for name, text in {"src/a.py": "x = 1\n", ".claude/hooks/h.py": "y = 1\n", "benchmarks/b.py": ""}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8", newline="\n")
    (root / "registry").mkdir()
    registry.rename(root / "registry" / "skills")
    suite = root / "benchmarks" / "suite.json"
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "system")
    suite.write_text(json.dumps(mini_suite()), encoding="utf-8")
    return root, suite, root / "benchmarks" / "freeze.json"


def test_freeze_needs_commits_and_detects_every_change(frozen_repo):
    root, suite, out = frozen_repo
    with pytest.raises(common.FreezeError, match="commit these"):
        common.freeze(root, suite, out, counts=False)
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "suite")
    data = common.freeze(root, suite, out, counts=False)
    assert data["git"]["system_commit"] != data["git"]["suite_commit"]
    common.verify_freeze(root, suite, out)
    with pytest.raises(common.FreezeError, match="exists"):
        common.freeze(root, suite, out, counts=False)

    (root / "src/a.py").write_text("x = 1\r\n", encoding="utf-8", newline="")  # a checkout with other line endings
    common.verify_freeze(root, suite, out)
    for name in ("src/a.py", ".claude/hooks/h.py", "registry/skills/sourdough-care.md", "benchmarks/suite.json", "src/new.py"):
        path = root / name
        old = path.read_bytes() if path.exists() else None
        path.write_text("changed", encoding="utf-8")
        with pytest.raises(common.FreezeError, match=path.name):
            common.verify_freeze(root, suite, out)
        path.write_bytes(old) if old is not None else path.unlink()
    common.verify_freeze(root, suite, out)


def test_freeze_refuses_a_system_changed_after_the_suite(frozen_repo):
    root, suite, out = frozen_repo
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "suite")
    (root / "src/a.py").write_text("x = 2\n", encoding="utf-8")
    git(root, "commit", "-q", "-am", "late tuning")
    with pytest.raises(common.FreezeError, match="before the suite"):
        common.freeze(root, suite, out, counts=False)


def test_missing_freeze_or_suite_stops_the_run(tmp_path):
    with pytest.raises(common.FreezeError, match="does not exist"):
        common.verify_freeze(path=tmp_path / "none.json")
    with pytest.raises(common.SuiteError, match="does not exist"):
        common.load_suite(tmp_path / "none.json")


def test_environment_cannot_change_the_measured_config(monkeypatch):
    before = common.router_settings()
    monkeypatch.setenv("SKILLGATE_THRESHOLD", "0.9")
    monkeypatch.setenv("SKILLGATE_RERANKER", "anthropic")
    assert common.router_settings() == before
    assert before["embeddings"] == before["reranker"] == "off"
    assert common.router_env()["SKILLGATE_THRESHOLD"] == str(before["threshold"])


# --- statistics and overlap ----------------------------------------------------------------------

def test_wilson_matches_published_values():
    low = common.wilson(0, 6)
    assert low["low"] == 0 and low["high"] == pytest.approx(0.3903, abs=1e-4)
    mid = common.wilson(5, 10)
    assert (mid["low"], mid["high"]) == (pytest.approx(0.2366, abs=1e-4), pytest.approx(0.7634, abs=1e-4))
    assert common.wilson(0, 0)["rate"] is None
    with pytest.raises(ValueError):
        common.wilson(3, 2)


def test_cluster_bootstrap_resamples_clusters_and_is_repeatable():
    clusters = [[1, 1, 1], [0, 0, 0], [1, 1, 1], [0, 0, 0]]

    def share(chosen):
        return sum(map(sum, chosen)) / sum(map(len, chosen))

    first = common.cluster_bootstrap(clusters, share, resamples=2000)
    assert first == common.cluster_bootstrap(clusters, share, resamples=2000)
    assert first["estimate"] == 0.5 and first["low"] == 0.0 and first["high"] == 1.0  # 4 clusters, not 12 values
    assert common.cluster_bootstrap([])["estimate"] is None
    some = common.cluster_bootstrap([1, None], lambda c: None if None in c else 1.0, resamples=200)
    assert some["estimate"] is None or some["undefined"] > 0


def test_atomic_write_keeps_the_old_file_on_failure(tmp_path):
    path = tmp_path / "a.json"
    common.write_json_atomic(path, {"a": 1})
    with pytest.raises(ValueError):
        common.write_json_atomic(path, {"a": float("nan")})
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}
    assert list(tmp_path.iterdir()) == [path]


def test_overlap_finds_shared_sequences_names_and_similarity():
    sources = [("old", "Please, re-render the user's big list quickly!")]
    report = common.overlap_report(
        [("a", "can you RE RENDER the users big list"), ("b", "render the users big thing"), ("c", "use regex safety here"),
         ("d", "and can you re render the page")], sources, ["regex-safety", "Regex Safety"])
    rows = {r["id"]: r for r in report["prompts"]}
    assert {h["sequence"] for h in rows["a"]["shared_sequences"]} == {"re render the users big", "render the users big list"}
    assert rows["b"]["shared_sequences"] == [] and rows["b"]["max_trigram_jaccard"] > 0.3
    assert rows["c"]["names_skill"] == ["regex-safety", "Regex Safety"]
    assert rows["d"]["shared_within_suite"][0]["sequence"] == "can you re render the"
    assert (report["violations"], report["naming"], report["within_suite"]) == (1, 1, 1)


def test_overlap_sources_cover_every_kind_of_earlier_text():
    found = {where.split(":")[0].split("/")[0] for where, _ in common.overlap_sources()}
    assert found == {"registry", "bench_tasks", "tests", "docs"}


# --- distractor library ----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def distractors():
    return library.generate(max(library.SIZES) - 30, frozenset(common.read_meta()))


def test_no_distractor_does_a_real_skills_job(distractors):
    assert len(distractors) == 29_970
    assert [s.id for s in distractors if library.blocked_by(library.positive_text(s))] == []


# Judged by hand from the real skills' descriptions; kept apart from the generator's own lists on purpose.
NEVER = [
    ("GitHub Actions", "nightly long-running suites"), ("GitHub Actions", "build artefact retention"),
    ("GitHub Actions", "preview environments"), ("GitHub Actions", "deployment approvals"), ("GitHub", "canary deployments"),
    ("Terraform", "firewall rule tuning"), ("Terraform", "employee access reviews"), ("Terraform", "account structure"),
    ("pytest", "parallel execution"), ("pytest", "marker and tag governance"), ("Python", "test data generation"),
    ("FastAPI", "test data generation"), ("Bash", "file synchronisation"), ("Bash", "scheduled reminders"), ("Bash", "rollback automation"),
    ("FastAPI", "multi-tenant data separation"), ("Express", "multi-tenant data separation"),
    ("Docker", "health probe settings"), ("Docker Compose", "local development environments"),
    ("Python", "dead letter handling"), ("JavaScript", "source map upload"), ("Python", "business event monitoring"),
    ("PostgreSQL", "hierarchical data modelling"), ("click", "installer packaging"), ("React", "infinite scrolling feeds"),
    ("TypeScript", "path alias resolution"), ("Next.js", "comparison pages"), ("Tailwind", "dark mode theming"),
]
ALLOWED = [
    ("React", "drag and drop ordering"), ("PostgreSQL", "point-in-time recovery"), ("Redis", "leaderboards"),
    ("FastAPI", "webhook delivery"), ("Bash", "prompt customisation"), ("Kubernetes", "health probe settings"),
    ("Playwright", "visual comparison"), ("GitLab", "canary deployments"), ("Python", "alert fatigue reduction"),
]


def test_hand_judged_duplicates_never_appear(distractors):
    present = {(s.tech, s.problem) for s in distractors}
    vocabulary = {(t, p.noun) for c in library.CLUSTERS for t in (*c.known, *c.other) for p in c.problems}
    assert [pair for pair in NEVER if pair not in vocabulary] == []  # a typo here would test nothing
    assert [pair for pair in NEVER if pair in present] == []
    assert [pair for pair in ALLOWED if pair not in present] == []


def test_the_ownership_table_names_things_that_exist():
    techs = {t for c in library.CLUSTERS for t in (*c.known, *c.other)} | {"cron", "Django", "Remix"}
    domains, nouns = {c.domain for c in library.CLUSTERS}, {p.noun for c in library.CLUSTERS for p in c.problems}
    for skill, rules in library.OWNED.items():
        assert skill in common.read_meta()
        for tech, domain, noun in rules:
            for options, known in ((tech, techs), (domain, domains), (noun, nouns)):
                assert options is None or set(options.split("|")) <= known, skill


def test_the_blocklist_recognises_every_real_skill_by_its_own_words():
    missed = []
    for skill_id, meta in common.read_meta().items():
        if meta.get("kind", "skill") == "skill":
            missed += [(skill_id, text) for text in [meta["description"], *meta["triggers_positive"]]
                       if skill_id not in library.blocked_by(f"{meta['name']}\n{text}")]
    assert missed == []


def test_ids_and_descriptions_are_unique_and_new(distractors):
    ids = {s.id for s in distractors}
    assert len(ids) == len(distractors) and not ids & set(common.read_meta())
    assert len({" ".join(sorted(set(common.words(s.description)))) for s in distractors}) == len(distractors)
    # Near copies that only swap the technology exist and are documented. Near copies about one technology and
    # one problem would be the same skill twice, so every such pair is compared.
    groups = {}
    for s in distractors:
        groups.setdefault((s.tech, s.problem or s.id.split("-")[0]), []).append(common.char_trigrams(s.description))
    close = sum(common.jaccard(a, b) > 0.9 for texts in groups.values() for i, a in enumerate(texts) for b in texts[:i])
    assert close <= len(distractors) // 1000


def test_every_size_has_the_same_mix(distractors):
    for size in (270, 2_970, 29_970):
        share = Counter(s.strategy for s in distractors[:size])
        assert share["same_tech"] / size == pytest.approx(0.45, abs=0.01)
        assert share["same_domain"] / size == pytest.approx(0.45, abs=0.01)
        assert share["over_generalized"] / size == pytest.approx(0.10, abs=0.01)
        assert len({s.domain for s in distractors[:size]}) >= 15


def test_generation_is_nested_and_repeatable(distractors):
    reserved = frozenset(common.read_meta())
    library.generate.cache_clear()
    assert library.generate(270, reserved) == distractors[:270]


def test_same_tech_really_uses_registry_technology(distractors):
    text = "\n".join(p.read_text(encoding="utf-8") for p in common.REGISTRY.glob("*.md")).lower()
    assert [t for t in library.REGISTRY_TECH if t.lower().split()[-1] not in text] == []
    assert all(s.tech in library.REGISTRY_TECH for s in distractors if s.strategy == "same_tech")


def test_distractor_files_follow_the_registry_schema(distractors, tmp_path):
    from router.registry import parse_skill

    for skill in random.Random(2).sample(distractors, 150):
        path = tmp_path / f"{skill.id}.md"
        path.write_text(skill.markdown(), encoding="utf-8")
        parsed = parse_skill(path)
        assert (parsed.id, parsed.name, parsed.description) == (skill.id, skill.name, skill.description)
        assert tuple(parsed.triggers_positive) == skill.triggers_positive and 6 <= len(skill.triggers_positive) <= 8
        assert len(parsed.triggers_negative) == 2 and parsed.verification_rules == [] and parsed.body
        assert len(set(skill.triggers_positive)) == len(skill.triggers_positive)
        assert "{" not in skill.markdown()
    meta = common.read_meta(tmp_path)
    listed = {s.id: s.listing() for s in bench_arms.read_registry(tmp_path)}
    chosen = next(s for s in distractors if s.id in meta)
    assert chosen.listing() == listed[chosen.id]


def test_prepare_builds_once_and_rebuilds_when_the_registry_changes(registry, tmp_path):
    root = tmp_path / "libraries"
    first = library.prepare(24, registry, root)
    assert first.index["complete"] and first.index["skills"] == 24
    assert len(list(first.registry.glob("*.md"))) == 24
    stamp = (root / "n24" / "ready.json").stat().st_mtime_ns
    assert library.prepare(24, registry, root) == first
    assert (root / "n24" / "ready.json").stat().st_mtime_ns == stamp
    path = registry / "sourdough-care.md"
    path.write_text(path.read_text(encoding="utf-8").replace("Body of", "New body of"), encoding="utf-8")
    library.prepare(24, registry, root)
    assert (root / "n24" / "ready.json").stat().st_mtime_ns != stamp


def test_prepare_fails_on_an_incomplete_index(registry, tmp_path, monkeypatch):
    import router

    monkeypatch.setattr(router, "build_index", lambda *a, **k: {"complete": False, "persisted": True, "skills": 24}, raising=False)
    with pytest.raises(RuntimeError, match="incomplete"):
        library.prepare(24, registry, tmp_path / "libraries")
    assert not (tmp_path / "libraries" / "n24" / "ready.json").exists()


# --- bm25 --------------------------------------------------------------------------------------

def test_bm25_matches_the_formula():
    docs = {"a": "orchid orchid water", "b": "orchid bicycle", "c": "bicycle wheel gear chain"}
    average = (3 + 2 + 4) / 3

    def by_hand(tf, df, length):
        idf = math.log(1 + (3 - df + 0.5) / (df + 0.5))
        return idf * tf * 2.2 / (tf + 1.2 * (1 - 0.75 + 0.75 * length / average))

    found = dict(routing.Bm25(docs.items()).search("the orchids and water"))
    assert found == {"a": pytest.approx(by_hand(2, 2, 3) + by_hand(1, 1, 3)), "b": pytest.approx(by_hand(1, 2, 2))}


def test_bm25_returns_nothing_without_a_shared_word_and_breaks_ties_by_hash():
    index = routing.Bm25([(f"doc-{i:02d}", "same words here") for i in range(30)])
    assert index.search("unrelated") == [] and index.search("") == []
    ids = [i for i, _ in index.search("words")]
    assert len(ids) == 10 and ids != sorted(ids)


# --- metrics -----------------------------------------------------------------------------------

def row(system="skillgate", gold=("g",), ranking=("g",), selected=None, category="single", lures=(), **extra):
    base = {"system": system, "gold": list(gold), "ranking": list(ranking), "category": category, "lures": list(lures),
            "size": 30, "id": "p", **extra}
    if system == "skillgate":
        base["selected"] = list(selected if selected is not None else ranking[:1])
    return {**base, **routing.judge_row(base)}


def test_row_outcomes():
    assert row()["outcome"] == "correct"
    missed = row(ranking=("w", "g"), selected=())
    assert (missed["outcome"], missed["hit1"], missed["recall2"], missed["rr10"]) == ("none", 0, 1.0, 0.5)
    assert row(ranking=("w", "g"))["outcome"] == "hijack"
    assert row(gold=(), selected=())["outcome"] == "abstained"
    assert row(gold=(), selected=("w",))["outcome"] == "false_positive"
    assert row("flat-listing", gold=())["outcome"] == "n/a"
    both = row(gold=("g", "h"), ranking=("h", "w", "g"), selected=("h", "g"))
    assert (both["hit1"], both["recall2"], both["fc2"], both["all_gold_selected"]) == (1, 0.5, 0, 1)
    nothing = row("flat-listing", ranking=())
    assert (nothing["outcome"], nothing["rr10"], nothing["gold_rank"]) == ("none", 0.0, None)


def test_metrics_keep_errors_abstentions_and_false_positives_apart():
    rows = [row(), row(selected=()), *[row(ranking=("w1", "g")) for _ in range(3)], row(ranking=("w2",)),
            row(gold=(), selected=("w1",), category="negative"), row(gold=(), selected=(), category="negative")]
    m = routing.metrics(rows, {"w1": "registry distractor", "w2": "synthetic same_tech"}, resamples=50)
    assert (m["acc"]["k"], m["acc"]["n"], m["abstained_on_positive"]["k"], m["hijack"]["k"]) == (1, 6, 1, 4)
    assert m["hijack"]["top3_share"] == 1.0 and m["hijack"]["gini"] == pytest.approx(0.25)
    assert m["hijack"]["by_origin"] == {"registry distractor": 3, "synthetic same_tech": 1}
    assert (m["fpr"]["k"], m["fpr"]["n"]) == (1, 2)
    flat = routing.metrics([row("flat-listing"), row("flat-listing", gold=(), category="negative")], {}, resamples=50)
    assert flat["fpr"] is None and flat["acc"] is None and flat["hijack"]["top3_share"] is None and flat["hijack"]["gini"] is None


def test_gini():
    assert routing.gini([]) is None
    assert routing.gini([2, 2, 2]) == 0
    assert routing.gini([1, 1, 10]) == pytest.approx(0.5)


def test_a_flat_curve_has_a_slope_of_exactly_zero():
    flat = routing.fit({n: {"p": 1.0, "q": 0.0} for n in (30, 300, 3000, 30000)}, resamples=20)
    assert (str(flat["b"]), str(flat["b_low"])) == ("0.0", "0.0")


def test_slope_recovers_a_known_line_and_equals_ols_on_the_mean():
    sizes = (30, 300, 3000, 30000)
    exact = routing.fit({n: {"p": 0.9 - 0.05 * math.log(n)} for n in sizes}, resamples=20)
    assert exact["a"] == pytest.approx(0.9) and exact["b"] == pytest.approx(0.05)
    rng = random.Random(3)
    outcomes = {n: {p: float(rng.random() < 0.6) for p in range(20)} for n in sizes}
    fitted = routing.fit(outcomes, resamples=500)
    x, y = [math.log(n) for n in sizes], [sum(outcomes[n].values()) / 20 for n in sizes]
    mx, my = sum(x) / 4, sum(y) / 4
    slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sum((a - mx) ** 2 for a in x)
    assert fitted["b"] == pytest.approx(-slope) and fitted["a"] == pytest.approx(my - slope * mx)
    assert fitted["b_low"] <= fitted["b"] <= fitted["b_high"]


# --- the whole step, on the made-up registry ----------------------------------------------------------

def test_accuracy_run_end_to_end(registry, tmp_path):
    results = routing.run_accuracy(mini_suite(), (4, 24), registry=registry, libraries=tmp_path / "lib", resamples=50)
    assert len(results["rows"]) == 5 * 3 * 2
    assert results["libraries"]["24"]["synthetic"] == 20
    first = next(r for r in results["rows"] if r["id"] == "s1" and r["system"] == "skillgate")
    assert first["ranking"][0] == "bicycle-repair"
    assert set(results["sets"]) == {"routing", "stress"}
    assert set(results["sets"]["routing"]["slopes"]) == {
        "skillgate acc", "skillgate hit1", "flat-description hit1", "flat-listing hit1"}
    json.dumps(results, allow_nan=False)
    text = routing.tables(results)
    assert "FPR" in text and "slope skillgate acc" in text
    import xml.etree.ElementTree as ElementTree

    ElementTree.fromstring(routing.plot(results))


@pytest.mark.parametrize("reason", ["router error: KeyError", "x matches [index is still being built; run `y`]"])
def test_an_unusable_decision_stops_the_run(registry, tmp_path, monkeypatch, reason):
    import router

    real = router.route

    def broken(*args, **kwargs):
        result = real(*args, **kwargs)
        result.reason = reason
        return result

    monkeypatch.setattr(router, "route", broken)
    with pytest.raises(routing.InvalidRun):
        routing.run_accuracy(mini_suite(), (4,), registry=registry, libraries=tmp_path / "lib", resamples=10)


def test_a_ranking_that_disagrees_with_route_stops_the_run(registry, tmp_path, monkeypatch):
    real = routing.SkillGate.ranking
    monkeypatch.setattr(routing.SkillGate, "ranking", lambda self, prompt: real(self, prompt)[::-1])
    with pytest.raises(routing.InvalidRun, match="differs"):
        routing.run_accuracy(mini_suite(), (24,), registry=registry, libraries=tmp_path / "lib", resamples=10)


def test_main_refuses_to_run_without_a_freeze(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "verify_freeze", lambda *a, **k: (_ for _ in ()).throw(common.FreezeError("changed since the freeze: src/a.py")))
    monkeypatch.setattr(routing, "RESULTS", tmp_path / "results.json")
    monkeypatch.setattr(routing, "run_accuracy", lambda *a, **k: pytest.fail("a prompt was routed"))
    assert routing.main(["--sizes", "30"]) == 1
    assert "src/a.py" in capsys.readouterr().err and not (tmp_path / "results.json").exists()


def fake_freeze(*args, **kwargs):
    return {"git": {}, "suite_sha256": "s", "trees": {}, "router_config": {}, "harness_files": {}}


def test_a_partial_run_leaves_the_full_results_alone(registry, tmp_path, monkeypatch, capsys):
    full = tmp_path / "results.json"
    full.write_text("{}", encoding="utf-8")
    real = routing.run_accuracy
    monkeypatch.setattr(common, "verify_freeze", fake_freeze)
    monkeypatch.setattr(common, "load_suite", lambda *a, **k: mini_suite())
    monkeypatch.setattr(common, "RUNS", tmp_path / "runs")
    (tmp_path / "runs").mkdir()
    monkeypatch.setattr(routing, "RESULTS", full)
    monkeypatch.setattr(routing, "run_accuracy", lambda s, sizes: real(s, sizes, registry=registry, libraries=tmp_path / "lib", resamples=10))
    assert routing.main(["--sizes", "4,24"]) == 0
    assert full.read_text(encoding="utf-8") == "{}"
    partial = json.loads((tmp_path / "runs" / "eval_routing_partial.json").read_text(encoding="utf-8"))
    assert partial["official"] is False and partial["freeze"]["library_generator_as_frozen"] is False
    assert "changed since the freeze" in capsys.readouterr().err


def test_rehearsal_shows_and_saves_no_results(registry, tmp_path, monkeypatch, capsys):
    suite = tmp_path / "suite.json"
    suite.write_text(json.dumps(mini_suite()), encoding="utf-8")
    monkeypatch.setattr(common, "load_suite", lambda *a, **k: mini_suite())
    real = routing.run_accuracy
    monkeypatch.setattr(routing, "run_accuracy", lambda s, sizes: real(s, sizes, registry=registry, libraries=tmp_path / "lib", resamples=10))
    monkeypatch.setattr(routing, "RESULTS", tmp_path / "results.json")
    assert routing.main(["--rehearse", str(suite), "--sizes", "4"]) == 0
    out = capsys.readouterr().out
    assert "seconds" in out and "Hit@1" not in out and not (tmp_path / "results.json").exists()


def test_latency_measures_every_path(registry, tmp_path):
    results = routing.run_latency(mini_suite(), (24,), registry=registry, libraries=tmp_path / "lib", samples=2, cold_samples=1)
    row = results["sizes"]["24"]
    assert set(row) == {"in_process_warm", "cold_cache_first_route", "hook_fresh_process", "hook_via_daemon", "daemon_request"}
    for path, value in row.items():
        assert value["failures"] == {}, path
        assert value["n"] == (1 if path == "cold_cache_first_route" else 2) and value["p50"] > 0
    assert "daemon_request" in routing.latency_table(results)
