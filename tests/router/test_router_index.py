"""Index freshness, damage, concurrency, bad input and the decision log."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from router_fixtures import SKILLS, write_skill

import router.index as index_module
from router import RouterConfig, load_registry, load_skill, route
from router.routelog import append_line

PROMPT = "our docker image is 2 GB, shrink it"


def top(prompt, cwd, **kwargs):
    result = route(prompt, cwd, **kwargs)
    return result.selected_skills[0] if result.selected_skills else None


def test_index_follows_added_edited_and_deleted_files(registry, empty_dir):
    assert top("calibrate the kiln thermocouple", empty_dir) is None
    path = write_skill(registry, "kiln-care", triggers_positive=["calibrate a kiln thermocouple"], description="Kilns.")
    assert top("calibrate the kiln thermocouple", empty_dir) == "kiln-care"
    write_skill(registry, "kiln-care", triggers_positive=["prune the bonsai tree roots"], description="Trees.")
    os.utime(path, ns=(1, 1))
    assert top("calibrate the kiln thermocouple", empty_dir) is None
    assert top("prune my bonsai tree roots", empty_dir) == "kiln-care"
    assert load_skill("kiln-care").description == "Trees."
    path.unlink()
    assert top("prune my bonsai tree roots", empty_dir) is None


def test_warm_route_does_not_import_yaml_or_network_code(registry, empty_dir):
    route(PROMPT, empty_dir)
    code = ("import sys; from router import route, load_skill; r = route(sys.argv[1], sys.argv[2]); load_skill(r.selected_skills[0]);"
            "print([m for m in ('yaml', 'urllib.request', 'inspect', 'ssl') if m in sys.modules])")
    done = subprocess.run([sys.executable, "-c", code, PROMPT, str(empty_dir)], capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "[]", done.stderr


def test_malformed_files_are_skipped(registry, empty_dir):
    (registry / "no-frontmatter.md").write_text("hello", encoding="utf-8")
    (registry / "bad-yaml.md").write_text("---\nid: [\n---\nx", encoding="utf-8")
    (registry / "wrong-id.md").write_text("---\nid: other\ndescription: docker image shrink\n---\nx", encoding="utf-8")
    (registry / "binary-junk.md").write_bytes(b"\xff\xfe\x00" * 100)
    bomb = "a: &a [x,x,x,x,x,x,x,x,x]\n" + "".join(f"{c}: &{c} [{','.join(['*' + p] * 9)}]\n" for p, c in zip("abcdefg", "bcdefgh"))
    (registry / "yaml-bomb.md").write_text(f"---\nid: yaml-bomb\n{bomb}---\nx", encoding="utf-8")
    assert top(PROMPT, empty_dir) == "container-slim"
    assert {s.id for s in load_registry()} == set(SKILLS)


def test_corrupt_cache_is_rebuilt(registry, empty_dir, tmp_path):
    route(PROMPT, empty_dir)
    (cache,) = (tmp_path / "cache").glob("*.sqlite")
    cache.write_bytes(b"not a database" * 500)
    assert top(PROMPT, empty_dir) == "container-slim"
    assert cache.read_bytes()[:6] == b"SQLite"


def test_unusable_cache_folder_falls_back_to_memory(registry, empty_dir, tmp_path, monkeypatch):
    blocked = tmp_path / "blocked"
    blocked.write_text("a file, not a folder", encoding="utf-8")
    monkeypatch.setenv("SKILLGATE_CACHE_DIR", str(blocked))
    assert top(PROMPT, empty_dir) == "container-slim"
    assert load_skill("container-slim").body


def test_works_without_fts5(registry, empty_dir, monkeypatch):
    monkeypatch.setattr(index_module, "_FTS", "CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5_missing(x)")
    assert top(PROMPT, empty_dir) == "container-slim"
    assert top("this SELECT with three joins is slow, can you optimise it", empty_dir) == "query-tuning"
    write_skill(registry, "kiln-care", triggers_positive=["calibrate a kiln thermocouple"], description="Kilns.")
    assert top("calibrate the kiln thermocouple", empty_dir) == "kiln-care"


def test_partial_build_keeps_progress_and_says_so(registry, empty_dir, monkeypatch):
    monkeypatch.setattr("router.engine.INDEX_BUDGET", 0.0)
    result = route(PROMPT, empty_dir)
    assert result.selected_skills == [] and "--build" in result.reason


@pytest.mark.parametrize("folder", ["missing", "empty"])
def test_missing_or_empty_registry(tmp_path, empty_dir, folder):
    if folder == "empty":
        (tmp_path / folder).mkdir()
    result = route(PROMPT, empty_dir, registry_dir=tmp_path / folder)
    assert result.selected_skills == [] and result.tokens_saved == 0 and "no usable skills" in result.reason


def test_concurrent_processes_agree_and_log_whole_lines(registry, empty_dir, tmp_path):
    # On a slow computer a prompt gives up waiting while another process still builds the index. It says so and may try again.
    code = ("import sys; from router import route\n"
            "done = 0\n"
            "while done < 5:\n r = route(sys.argv[1], sys.argv[2], session_id='s' * 3000)\n if 'still being built' in r.reason: continue\n"
            " assert r.selected_skills == ['container-slim'], r\n done += 1")
    workers = [subprocess.Popen([sys.executable, "-c", code, PROMPT, str(empty_dir)], stderr=subprocess.PIPE, text=True) for _ in range(6)]
    for worker in workers:
        _, errors = worker.communicate(timeout=120)
        assert worker.returncode == 0, errors
    lines = (tmp_path / "logs" / "routes.jsonl").read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines]
    routed = [r for r in records if "still being built" not in r["reason"]]
    assert len(routed) == 30
    assert all(r["winner"] == "container-slim" for r in routed)


def test_log_record_matches_the_contract_and_hides_the_prompt(registry, empty_dir, tmp_path, monkeypatch):
    result = route(PROMPT, empty_dir, session_id="s1", prompt_id="p1")
    log = tmp_path / "logs" / "routes.jsonl"
    record = json.loads(log.read_text(encoding="utf-8"))
    assert set(record) == {"ts", "session_id", "prompt_id", "prompt_sha256", "cwd", "latency_ms", "stage_ms", "candidates", "winner",
                           "selected_skills", "confidence", "reason", "decided_by", "injected_tokens", "tokens_saved"}
    assert record["prompt_sha256"] == hashlib.sha256(PROMPT.encode()).hexdigest()
    assert (record["session_id"], record["prompt_id"], record["winner"]) == ("s1", "p1", "container-slim")
    assert record["candidates"] == result.candidates and len(result.candidates) <= 5
    assert PROMPT not in log.read_text(encoding="utf-8")
    monkeypatch.setenv("SKILLGATE_LOG_PROMPTS", "1")
    route(PROMPT, empty_dir)
    assert json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["prompt"] == PROMPT


def test_a_held_log_lock_delays_but_does_not_block(tmp_path):
    from router import routelog

    lock = os.open(str(tmp_path / "x.jsonl.lock"), os.O_RDWR | os.O_CREAT)
    try:
        assert routelog._try_lock(lock)
        started = time.monotonic()
        code = ("import sys; from pathlib import Path; from router.routelog import append_line;"
                "sys.exit(0 if append_line(Path(sys.argv[1]), {}, 0.1) is False else 1)")
        assert subprocess.run([sys.executable, "-c", code, str(tmp_path / "x.jsonl")], timeout=60).returncode == 0
        assert time.monotonic() - started < 30
    finally:
        os.close(lock)
    assert append_line(tmp_path / "x.jsonl", {"a": 1}) is True


@pytest.mark.parametrize("prompt", [
    None, "", "   \n", 7, "\ud800 broken surrogate docker", "x" * 1_000_000, "docker " * 200_000, '" OR 1=1 -- NEAR( AND NOT * ^ : {pos}:',
    "\0\0", "'; DROP TABLE skills; --", "🐳" * 5000, "```" * 9999, "a-" * 50_000, "<!--" * 1000, "don't use " * 5000,
])
def test_route_survives_any_prompt(registry, empty_dir, prompt):
    result = route(prompt, empty_dir)
    assert not result.reason.startswith("router error"), result.reason
    assert result.latency_ms < 5000
    if not isinstance(prompt, str) or not prompt.strip():
        assert result.decided_by == "empty_prompt"


@pytest.mark.parametrize("cwd", [None, "", "Z:/no/such/place", "\0", 5, Path("relative/missing")])
def test_route_survives_any_cwd(registry, cwd):
    result = route(PROMPT, cwd)
    assert result.selected_skills == ["container-slim"], result.reason


def test_git_changes_are_seen_and_broken_git_is_tolerated(registry, tmp_path):
    import shutil

    from router.workspace import inspect_workspace

    folder = tmp_path / "repo"
    folder.mkdir()
    (folder / "app.sql").write_text("select 1", encoding="utf-8")
    if shutil.which("git"):
        subprocess.run(["git", "init", "-q", str(folder)], check=True, timeout=60)
        assert "app.sql" in inspect_workspace(folder, time.monotonic() + 20, git_timeout=20).changed
    broken = tmp_path / "broken"
    (broken / ".git").mkdir(parents=True)
    assert inspect_workspace(broken, time.monotonic() + 5).changed == set()


def test_workspace_scan_is_bounded(tmp_path):
    from router.workspace import MAX_ENTRIES, inspect_workspace

    for i in range(MAX_ENTRIES + 200):
        (tmp_path / f"f{i}.py").touch()
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.tsx").touch()
    found = inspect_workspace(tmp_path, time.monotonic() + 30)
    assert found.truncated and len(found.names) <= MAX_ENTRIES and "x.tsx" not in found.names


def test_env_file_is_read_and_the_real_environment_wins(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    (home / ".env").write_text(
        '# comment\nexport SKILLGATE_RERANKER="gemini"  # note\nSKILLGATE_THRESHOLD=0.7 # x\nGEMINI_API_KEY=\'from-file\'\nSKILLGATE_RERANK_TIMEOUT=99\n'
        "SKILLGATE_EMBEDDINGS=nonsense\nSKILLGATE_RERANK_MODEL=\n", encoding="utf-8")
    config = RouterConfig.from_env({"SKILLGATE_HOME": str(home), "SKILLGATE_THRESHOLD": "0.5"})
    assert (config.reranker, config.threshold, config.keys, config.rerank_timeout) == ("gemini", 0.5, {"GEMINI_API_KEY": "from-file"}, 3.0)
    assert config.embeddings == "off" and config.log_dir == home / "logs"
    assert "from-file" not in repr(config)


def test_large_registry_skips_the_scan_but_sees_added_files_and_builds(registry, empty_dir, monkeypatch):
    from router import build_index

    monkeypatch.setattr(index_module, "LARGE", 5)
    build_index()
    with monkeypatch.context() as patch:
        patch.setattr(index_module, "scan_registry", lambda folder: pytest.fail("scanned"))
        assert top(PROMPT, empty_dir) == "container-slim"
    write_skill(registry, "kiln-care", triggers_positive=["calibrate a kiln thermocouple"], description="Kilns.")
    os.utime(registry, ns=(5, 5))
    assert top("calibrate the kiln thermocouple", empty_dir) == "kiln-care"
