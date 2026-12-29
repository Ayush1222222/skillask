"""Unit tests for multi-view chunking, atomic persistence, intent gate, clause splitting,
and calibrated cross-encoder hybrid routing.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np
import pytest
from router_fixtures import write_skill

from router import RouterConfig, build_index, route
from router.chunks import best_chunk, build_views, chunk_body, ecosystem_mismatch_penalty
from router.hybrid import _bg_stats, route_hybrid
from router.index import Index, cache_file
from router.intent import classify_intent, split_clauses
from router.local_ir import VectorStore, _store_paths, load_vector_store
from router.models import Skill
from router.workspace import Workspace


# --- Multi-view chunking ------------------------------------------------------------------------

def test_chunk_body_overlaps_and_respects_max():
    body = "\n\n".join(f"## Section {i}\n" + (" ".join(f"word{i}_{j}" for j in range(110))) for i in range(6))
    chunks = chunk_body(body, target_words=180, overlap_words=40, max_chunks=5)
    assert 2 <= len(chunks) <= 5
    # Verify non-empty passages preserve section content
    assert any("word0_0" in c for c in chunks)
    assert best_chunk(["word3_55"], chunks).count("word3_") > 20


def test_build_views_separates_intent_body_and_negative():
    skill = Skill(
        id="pg-tuning",
        name="Postgres Tuning",
        description="Optimize slow PostgreSQL queries and indexes.",
        triggers_positive=["speed up slow postgres query", "fix full table scan"],
        triggers_negative=["Do NOT route here if you are doing Swift Core Data migration (use mobile-db instead)."],
        file_signals=["*.sql"],
        body="## Query Plans\nAlways run EXPLAIN ANALYZE before adding an index.\n" * 15,
    )
    views = build_views(skill)
    assert "Postgres Tuning" in views["view_intent"]
    assert "speed up slow postgres query" in views["view_intent"]
    assert views["view_body"]
    assert views["view_negative"] == ["you are doing Swift Core Data migration"]
    assert "sql_db" in views["ecosystems"]
    assert views["allow_qa"] is False


def test_ecosystem_mismatch_penalty_is_general():
    assert ecosystem_mismatch_penalty({"ios_native"}, {"sql_db", "python"}) >= 0.65
    assert ecosystem_mismatch_penalty({"android_native"}, {"js_ts_web"}) >= 0.65
    assert ecosystem_mismatch_penalty({"spreadsheet"}, {"python", "sql_db"}) >= 0.65
    assert ecosystem_mismatch_penalty({"python"}, {"python", "sql_db"}) == 0.0
    assert ecosystem_mismatch_penalty({"ios_native"}, {"ios_native", "python"}) == 0.0
    assert ecosystem_mismatch_penalty(set(), {"python"}) == 0.0


# --- Intent pre-filter & clause splitting -------------------------------------------------------

@pytest.mark.parametrize("msg", [
    '<SYSTEM_MESSAGE>Task id "abc-123" finished with exit code 0.</SYSTEM_MESSAGE>',
    "[Message] timestamp=2026-12-28T17:00:00Z sender=worker-1 priority=HIGH\nDone.",
    'Task id "run-9" finished successfully.',
    '{"event": "heartbeat", "status": "ok", "worker": "w2"}',
    "stdout: 14 passed in 1.2s",
])
def test_system_noise_is_rejected(msg):
    sig = classify_intent(msg)
    assert sig.is_system_noise and sig.reject_reason == "system_noise"


@pytest.mark.parametrize("prompt", [
    "Explain what a database lock timeout means in general",
    "What is the git command to stash untracked files?",
    "What formula would sum the last five matching rows in a sheet?",
    "Is there a way to undo a rebase before pushing?",
])
def test_pure_conceptual_qa_is_flagged(prompt):
    sig = classify_intent(prompt)
    assert not sig.is_system_noise
    assert sig.is_conceptual_qa


@pytest.mark.parametrize("prompt", [
    "Add rate limiting to my FastAPI login endpoint",
    "Our Postgres report takes 40 seconds on 12M rows. Rewrite it to be faster.",
    "Every time we change the database schema it goes down. How do we do it without downtime?",
    "Draft a README with quickstart steps and config reference for this repository.",
])
def test_actionable_and_diagnostic_prompts_are_not_qa_blocked(prompt):
    sig = classify_intent(prompt)
    assert not sig.is_system_noise
    assert not sig.is_conceptual_qa


def test_clause_splitting_handles_compound_and_single_prompts():
    compound = "Harden our Dockerfile so it runs as non-root and also set up a GitHub Actions workflow to scan and push images."
    clauses = split_clauses(compound)
    assert len(clauses) == 2
    assert "dockerfile" in clauses[0].lower()
    assert "github" in clauses[1].lower()

    two_things = "Two things for the payments service: shrink the bloated Docker image; and write pytest unit tests for billing."
    clauses2 = split_clauses(two_things)
    assert len(clauses2) == 2

    single = "Rewrite the correlated subquery in reports.sql to use a window function."
    assert split_clauses(single) == [single]


# --- Atomic index persistence & multi-view FTS5 ------------------------------------------------

def test_atomic_cold_build_never_leaves_partial_db(tmp_path):
    reg = tmp_path / "reg"
    cache = tmp_path / "cache"
    write_skill(reg, "alpha-skill", description="Alpha desc.", triggers_positive=["tune alpha query"], body="Alpha body text.")
    target = cache_file(reg, cache)
    idx = Index.open(reg, cache, deadline=time.monotonic() - 1.0)
    try:
        assert not idx.complete
        assert not target.exists()
        assert not list(cache.glob("*.tmp.*"))
    finally:
        idx.close()

    idx2 = Index.open(reg, cache, deadline=time.monotonic() + 30.0)
    try:
        assert idx2.complete and idx2.count() == 1
        assert target.exists()
    finally:
        idx2.close()


def test_body_column_retrieves_and_neg_column_does_not(tmp_path, empty_dir):
    reg = tmp_path / "reg"
    cache = tmp_path / "cache"
    write_skill(
        reg,
        "deep-body",
        description="General backend utility.",
        triggers_positive=["configure backend handler"],
        triggers_negative=["Do NOT route here if you use zephyrquark widgets"],
        body="When debugging blorbflux serialization, always flush the buffer twice.",
    )
    idx = Index.open(reg, cache, deadline=time.monotonic() + 30.0)
    try:
        assert idx.search(["blorbflux"], include_body=True)
        assert not idx.search(["blorbflux"], include_body=False)
        assert not idx.search(["zephyrquark"], include_body=True)
    finally:
        idx.close()


# --- VectorStore integrity & hybrid cross-encoder abstention ------------------------------------

class _FakeBiEncoder:
    """Deterministic unit-vector encoder keyed on topic tokens for offline unit tests."""

    def __init__(self, dim: int = 8):
        self.dim = dim
        self.topics = [
            ("docker", "dockerfile", "container", "image", "root", "slim"),
            ("github", "workflow", "actions", "ci", "ghcr"),
            ("postgres", "sql", "query", "index", "table", "migration"),
            ("swift", "xcode", "core", "ios"),
            ("cache", "cdn", "redis", "ttl", "hit", "ratio"),
        ]

    def _vec(self, text: str) -> np.ndarray:
        low = text.lower()
        v = np.zeros(self.dim, dtype=np.float32)
        for i, keys in enumerate(self.topics):
            hits = sum(1 for k in keys if k in low)
            v[i] = float(hits)
        if np.linalg.norm(v) == 0:
            v[-1] = 1.0
        return v / np.linalg.norm(v)

    def encode(self, texts: list[str], batch_size: int = 64, *, max_chars: int = 600):
        return np.vstack([self._vec(t[:max_chars]) for t in texts])

    def encode_queries(self, queries: list[str]):
        return self.encode(queries)


class _FakeCrossEncoder:
    def __init__(self, scorer):
        self.scorer = scorer

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        return [float(self.scorer(q, d)) for q, d in pairs]


def test_vector_store_rejects_truncated_file(tmp_path):
    from router.local_ir import build_vector_store, clear_store_cache

    reg = tmp_path / "reg"
    cache = tmp_path / "cache"
    write_skill(reg, "docker-slim", description="Slim Docker images.", triggers_positive=["shrink docker image"], body="Use multi-stage builds.")
    idx = Index.open(reg, cache, deadline=time.monotonic() + 30.0)
    try:
        enc = _FakeBiEncoder()
        info = build_vector_store(idx, reg, cache, encoder=enc)
        assert info["skills"] == 1
        assert load_vector_store(reg, cache, idx.digest()) is not None
        clear_store_cache()
        paths = _store_paths(reg, cache, idx.digest())
        paths["intent"].write_bytes(b"short")
        assert load_vector_store(reg, cache, idx.digest()) is None
    finally:
        idx.close()


def test_hybrid_abstains_on_noise_and_selects_two_distinct_clauses(tmp_path):
    from router.local_ir import build_vector_store

    reg = tmp_path / "reg"
    cache = tmp_path / "cache"
    write_skill(reg, "docker-slim", name="Docker Slim", description="Harden and slim Dockerfiles.",
                triggers_positive=["harden dockerfile non-root", "shrink container image"],
                body="Use multi-stage builds and a non-root USER instruction.")
    write_skill(reg, "gh-ci", name="GitHub Actions CI", description="Build GitHub Actions workflows.",
                triggers_positive=["setup github actions workflow", "push image to ghcr"],
                body="Pin action SHAs and cache layers.")
    write_skill(reg, "db-migrate", name="DB Migration", description="Safe PostgreSQL schema changes.",
                triggers_positive=["safe postgres migration", "add column live traffic"],
                triggers_negative=["Do NOT route here if it is a Swift Core Data migration in Xcode."],
                file_signals=["*.sql"], body="Expand and contract schema migrations.")
    for i in range(8):
        write_skill(reg, f"noise-{i}", name=f"Noise {i}", description=f"Misc helper topic {i}.",
                    triggers_positive=[f"run misc task {i}"], body=f"Helper body {i}.")

    idx = Index.open(reg, cache, deadline=time.monotonic() + 30.0)
    try:
        enc = _FakeBiEncoder()
        build_vector_store(idx, reg, cache, encoder=enc)
        store = load_vector_store(reg, cache, idx.digest())
        assert store is not None

        def fake_ce(q: str, d: str) -> float:
            ql, dl = q.lower(), d.lower()
            if "dockerfile" in ql and "docker slim" in dl:
                return 4.5
            if "github actions" in ql and "github actions ci" in dl:
                return 4.2
            if "migration" in ql and "db migration" in dl:
                return 2.5
            return -5.5

        ce = _FakeCrossEncoder(fake_ce)
        ws = Workspace()

        # Compound prompt selects BOTH distinct skills.
        multi = route_hybrid(
            "Harden the Dockerfile to run as non-root and also set up a GitHub Actions workflow to push to GHCR.",
            idx, store, ws, bi_encoder=enc, cross_encoder=ce,
        )
        assert set(multi["selected"]) == {"docker-slim", "gh-ci"}, multi["reason"]

        # Foreign exclusive ecosystem (Swift/Xcode/Core Data) is penalized & abstained.
        foreign = route_hybrid(
            "Our Swift iOS app Core Data model needs a migration in Xcode.",
            idx, store, ws, bi_encoder=enc, cross_encoder=ce,
        )
        assert foreign["selected"] == [], foreign["reason"]

        # Pure conceptual Q&A is penalized & abstained.
        qa = route_hybrid(
            "Explain what a database migration means.",
            idx, store, ws, bi_encoder=enc, cross_encoder=ce,
        )
        assert qa["selected"] == [], qa["reason"]

        # System status report is rejected before retrieval.
        sys_msg = route_hybrid(
            '<SYSTEM_MESSAGE>Task id "job-1" finished with exit code 0.</SYSTEM_MESSAGE>',
            idx, store, ws, bi_encoder=enc, cross_encoder=ce,
        )
        assert sys_msg["selected"] == [] and sys_msg["decided_by"] == "prefilter"
    finally:
        idx.close()


def test_bg_stats_handles_small_and_large_pools():
    """The recorded results were made with this rule. An older version of this test, and of the docstring, described
    another one (the lower half of the pool), so it failed while the measured code was unchanged."""
    m, s = _bg_stats([5.0, 4.0, 3.0, 2.0, -2.0, -2.5, -3.0, -3.5, -4.0, -4.5])
    assert m == pytest.approx(-14.5 / 8) and s == pytest.approx(math.sqrt(80.75 / 8 - m * m))  # without the best two
    assert _bg_stats([-3.0, 4.0, -2.0, -1.0])[0] == pytest.approx(-2.0)  # without the best one, in any order
    assert _bg_stats([4.0, -2.0]) == (-2.0, 0.75)  # the spread never gets smaller than this
    assert _bg_stats([4.0]) == (4.0, 0.75)
    assert _bg_stats([]) == (-9.5, 1.0)
