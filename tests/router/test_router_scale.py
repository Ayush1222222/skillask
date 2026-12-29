"""Opt-in: SKILLGATE_SCALE_TEST=100000 python -m pytest tests/router/test_router_scale.py -q -s

Writes that many skill files, so it needs disk space (about 250 MB on NTFS for 100,000) and minutes.
"""
from __future__ import annotations

import os
import random
import statistics
import time

import pytest

SIZE = int(os.environ.get("SKILLGATE_SCALE_TEST") or 0)  # read before the fixtures clear the environment

VERBS = "optimize review write migrate test deploy secure refactor document debug profile validate configure monitor design".split()
THINGS = ("postgres react docker terraform kubernetes fastapi django redis kafka graphql css typescript pytest webpack nginx airflow spark "
          "pandas oauth jwt s3 lambda grpc rabbitmq elasticsearch mongodb vue svelte swift kotlin rust golang").split()
ASPECTS = ("query index component image module chart endpoint model cache topic schema layout type fixture bundle proxy dag job dataframe "
           "token bucket function service queue mapping collection store view thread crate package latency memory error log dashboard").split()
PROMPTS = ["optimize the postgres query, the report is slow", "secure this fastapi endpoint with jwt", "the docker image is huge, shrink it",
           "review my terraform module for the s3 bucket", "react component rerenders too often", "write pytest fixtures for the billing service"]


@pytest.mark.skipif(not SIZE, reason="set SKILLGATE_SCALE_TEST to a number of skills")
def test_large_registry(tmp_path, empty_dir):
    from router import build_index, route
    from router.registry import scan_registry

    rng, folder = random.Random(7), tmp_path / "registry"
    folder.mkdir()
    for i in range(SIZE):
        # A small shared vocabulary makes common words hit thousands of skills, as real ones would.
        triggers = [f"{rng.choice(VERBS)} the {rng.choice(THINGS)} {rng.choice(ASPECTS)} {rng.choice(ASPECTS)}" for _ in range(7)]
        rows = "".join(f"  - {t}\n" for t in triggers)
        (folder / f"skill-{i}.md").write_text(
            f"---\nid: skill-{i}\nname: Skill {i}\ndescription: Helps teams {triggers[0]} and {triggers[1]}.\nkind: skill\n"
            f"triggers_positive:\n{rows}triggers_negative:\n  - Do NOT route here if the task is {rng.choice(THINGS)} only.\n"
            f"file_signals: [\"*.py\"]\nverification_rules: []\n---\n\n" + "Work in small steps. Check the result.\n" * 40, encoding="utf-8")

    result = route(PROMPTS[0], empty_dir)
    print(f"\nfirst route, unbuilt index: {result.latency_ms:.0f} ms ({result.reason[-80:]})")
    assert result.latency_ms < 5000
    started = time.perf_counter()
    summary = build_index()
    print(f"build of {summary['skills']} skills: {time.perf_counter() - started:.1f} s")
    assert summary["complete"] and summary["skills"] == SIZE
    started = time.perf_counter()
    scan_registry(folder)
    print(f"folder scan: {(time.perf_counter() - started) * 1000:.0f} ms")
    times = [route(p, empty_dir).latency_ms for _ in range(5) for p in PROMPTS]
    print(f"warm route p50 {statistics.median(times):.0f} ms, max {max(times):.0f} ms")
    assert statistics.median(times) < 2000 and max(times) < 5000
