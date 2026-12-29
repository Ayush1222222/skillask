"""Shared pieces of the final evaluation: suite loading, freeze check, statistics, overlap check.

    python benchmarks/eval_common.py freeze     write benchmarks/freeze.json (after both commits)
    python benchmarks/eval_common.py verify     check the tree against it
    python benchmarks/eval_common.py validate   check the suite file only
    python benchmarks/eval_common.py overlap    look for phrasing shared with earlier material

None of these routes a prompt.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
import platform
import random
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

import yaml

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parent
# The 30 skills the evaluation was registered with. The live registry has grown since.
REGISTRY = ROOT / "benchmarks" / "frozen_registry"
SUITE = BENCH / "final_eval_suite.json"
FREEZE = BENCH / "freeze.json"
RUNS = BENCH / "runs"  # gitignored
SEED = 20261228
RESAMPLES = 10_000

# The hook scripts are part of the measured system too, so they are frozen with src/ and registry/.
FROZEN_TREES = ("src", "registry", ".claude/hooks")

ROUTING_COUNTS = {"single": 12, "multi": 6, "hard_distractor": 6, "negative": 6}
STRESS_COUNTS = {"single": 66, "multi": 14, "negative": 20}
STRESS_SINGLES_PER_SKILL = 3
E2E_POSITIVE, E2E_NEGATIVE, E2E_MIN_EDITS = 8, 4, 2

T = TypeVar("T")


class SuiteError(ValueError):
    """The suite file breaks the protocol. The message lists every problem found."""


class FreezeError(RuntimeError):
    """The tree cannot be frozen, or no longer matches the freeze."""


# --- files -----------------------------------------------------------------------------------

def write_json_atomic(path: Path, data: Any) -> None:
    """Readers see the old file or the new one, never half of one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            json.dump(data, out, ensure_ascii=False, indent=1, allow_nan=False)
            out.write("\n")
        for attempt in range(6):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:  # Windows: another process has the file open
                if attempt == 5:
                    raise
                time.sleep(0.05 * 2**attempt)
    finally:
        tmp.unlink(missing_ok=True)


def sha256_file(path: Path) -> str:
    """Hash with LF line endings, so a git checkout with autocrlf gives the same value."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def tree_files(root: Path, tree: str) -> dict[str, str]:
    """Relative POSIX path to sha256 for every .py and .md file under root/tree."""
    return {p.relative_to(root).as_posix(): sha256_file(p) for p in sorted((root / tree).rglob("*"))
            if p.suffix in (".py", ".md") and p.is_file() and "__pycache__" not in p.parts}


def files_digest(files: dict[str, str]) -> str:
    return hashlib.sha256("".join(f"{n}\0{h}\n" for n, h in sorted(files.items())).encode()).hexdigest()


# --- router settings ---------------------------------------------------------------------------

def router_config(registry_dir: Path, cache_dir: Path, log_dir: Path):
    """Shipped defaults built explicitly, so neither the environment nor .env can change a run."""
    from router import RouterConfig

    return RouterConfig(home=ROOT, registry_dir=Path(registry_dir), cache_dir=Path(cache_dir), log_dir=Path(log_dir))


def router_settings() -> dict[str, Any]:
    config = router_config(REGISTRY, RUNS, RUNS)
    return {"threshold": config.threshold, "embeddings": config.embeddings, "reranker": config.reranker,
            "total_budget": config.total_budget}


def router_env() -> dict[str, str]:
    """The same settings as environment variables, for hook processes. The real environment beats .env."""
    settings = router_settings()
    return {"SKILLGATE_THRESHOLD": str(settings["threshold"]), "SKILLGATE_EMBEDDINGS": settings["embeddings"],
            "SKILLGATE_RERANKER": settings["reranker"], "SKILLGATE_LOG_PROMPTS": "0"}


# --- suite -------------------------------------------------------------------------------------

def read_meta(directory: Path = REGISTRY) -> dict[str, dict[str, Any]]:
    """Registry frontmatter by id."""
    found = {}
    for path in sorted(directory.glob("*.md")):
        match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", path.read_text(encoding="utf-8"), re.S)
        if not match:
            raise ValueError(f"{path.name}: no YAML frontmatter")
        meta = yaml.safe_load(match.group(1))
        found[meta["id"]] = meta
    return found


def _is_ids(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value) and len(set(value)) == len(value)


def _is_files(value: Any) -> bool:
    return isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) and k and not Path(k).is_absolute() and ":" not in k
        and ".." not in Path(k).parts for k, v in value.items())


def suite_problems(suite: Any, kinds: dict[str, str], *, counts: bool = True) -> list[str]:
    """Every way the suite breaks the protocol. `kinds` maps registry ids to skill or distractor."""
    if not isinstance(suite, dict):
        return ["the suite is not a JSON object"]
    bad: list[str] = []
    if suite.get("version") != 1:
        bad.append("version must be 1")
    if suite.get("seed") != SEED:
        bad.append(f"seed must be {SEED}")
    if not isinstance(suite.get("provenance"), dict):
        bad.append("provenance must be an object")
    sections: dict[str, list[dict]] = {}
    ids: set[str] = set()
    prompts: dict[str, str] = {}
    for name in ("routing", "stress", "e2e"):
        rows = suite.get(name)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            bad.append(f"{name} must be a list of objects")
            rows = []
        sections[name] = rows
        for i, row in enumerate(rows):
            where = f"{name}[{i}]"
            if not isinstance(row.get("id"), str) or not row["id"]:
                bad.append(f"{where}: no id")
            elif row["id"] in ids:
                bad.append(f"{where}: id {row['id']} is used twice")
            else:
                ids.add(row["id"])
                where = row["id"]
            if not isinstance(row.get("prompt"), str) or not row["prompt"].strip():
                bad.append(f"{where}: no prompt")
            elif name != "e2e":
                key = " ".join(words(row["prompt"]))
                if key in prompts:
                    bad.append(f"{where}: same prompt as {prompts[key]}")
                prompts.setdefault(key, where)
            gold = row.get("gold")
            if not _is_ids(gold):
                bad.append(f"{where}: gold must be a list of distinct ids")
                continue
            for g in gold:
                if kinds.get(g) != "skill":
                    bad.append(f"{where}: gold {g} is {'a distractor' if g in kinds else 'not in the registry'}")

    for name, expected in (("routing", ROUTING_COUNTS), ("stress", STRESS_COUNTS)):
        seen = dict.fromkeys(expected, 0)
        for row in sections[name]:
            where, category = row.get("id"), row.get("category")
            if category not in expected:
                bad.append(f"{where}: unknown {name} category {category!r}")
                continue
            seen[category] += 1
            need = {"negative": 0, "multi": 2}.get(category, 1)
            if _is_ids(row.get("gold")) and len(row["gold"]) != need:
                bad.append(f"{where}: {category} needs exactly {need} gold, has {len(row['gold'])}")
            lures = row.get("lures", [])
            if not _is_ids(lures):
                bad.append(f"{where}: lures must be a list of distinct ids")
            else:
                bad += [f"{where}: lure {x} is not a registry distractor" for x in lures if kinds.get(x) != "distractor"]
                if category == "hard_distractor" and not lures:
                    bad.append(f"{where}: hard_distractor needs at least 1 lure")
        if counts and seen != expected:
            bad.append(f"{name} has {seen}, needs {expected}")
    if counts:
        per_skill = {k: 0 for k, kind in kinds.items() if kind == "skill"}
        for row in sections["stress"]:
            if row.get("category") == "single" and _is_ids(row.get("gold")) and len(row["gold"]) == 1:
                per_skill[row["gold"][0]] = per_skill.get(row["gold"][0], 0) + 1
        bad += [f"stress has {n} single prompts for {k}, needs {STRESS_SINGLES_PER_SKILL}"
                for k, n in per_skill.items() if n != STRESS_SINGLES_PER_SKILL]

    routing = {r["id"]: r for r in sections["routing"] if isinstance(r.get("id"), str)}
    tally = {"build": 0, "edit": 0, "negative": 0}
    used: set[str] = set()
    for row in sections["e2e"]:
        where, kind, source = row.get("id"), row.get("kind"), routing.get(row.get("routing_id"))
        if source is None:
            bad.append(f"{where}: routing_id {row.get('routing_id')!r} does not exist")
        else:
            if row["routing_id"] in used:
                bad.append(f"{where}: routing_id {row['routing_id']} is used twice")
            used.add(row["routing_id"])
            if row.get("prompt") != source.get("prompt"):
                bad.append(f"{where}: prompt differs from {row['routing_id']}")
            if row.get("gold") != source.get("gold"):
                bad.append(f"{where}: gold differs from {row['routing_id']}")
        if kind not in tally:
            bad.append(f"{where}: unknown kind {kind!r}")
        else:
            tally[kind] += 1
            if _is_ids(row.get("gold")) and (kind == "negative") != (not row["gold"]):
                bad.append(f"{where}: kind {kind} does not fit its gold")
        for field in ("seeds", "tests"):
            if not _is_files(row.get(field, {})):
                bad.append(f"{where}: {field} must map relative paths to text")
        if kind == "edit" and not row.get("seeds"):
            bad.append(f"{where}: an edit task needs seed files")
        for field in ("requires", "expect_files"):
            if not _is_ids(row.get(field, [])):
                bad.append(f"{where}: {field} must be a list of distinct strings")
    if counts and (tally["build"] + tally["edit"], tally["negative"]) != (E2E_POSITIVE, E2E_NEGATIVE):
        bad.append(f"e2e has {tally}, needs {E2E_POSITIVE} positive and {E2E_NEGATIVE} negative")
    if counts and tally["edit"] < E2E_MIN_EDITS:
        bad.append(f"e2e has {tally['edit']} edit tasks, needs at least {E2E_MIN_EDITS}")
    return bad


def load_suite(path: Path = SUITE, registry_dir: Path = REGISTRY, *, counts: bool = True) -> dict[str, Any]:
    """Load and fully validate the suite; optional fields are filled in. `counts=False` is for fixtures."""
    try:
        suite = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SuiteError(f"{path} does not exist") from None
    except ValueError as error:
        raise SuiteError(f"{path} is not valid JSON: {error}") from None
    kinds = {i: m.get("kind", "skill") for i, m in read_meta(registry_dir).items()}
    problems = suite_problems(suite, kinds, counts=counts)
    if problems:
        raise SuiteError(f"{path} has {len(problems)} problems:\n  " + "\n  ".join(problems))
    for row in suite["routing"]:
        row.setdefault("lures", [])
    for row in suite["e2e"]:
        for field, empty in (("seeds", {}), ("tests", {}), ("requires", []), ("expect_files", [])):
            row.setdefault(field, empty)
    return suite


# --- freeze ------------------------------------------------------------------------------------

def _git(root: Path, *args: str) -> str:
    try:
        run = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise FreezeError(f"git {args[0]} failed: {error}") from None
    if run.returncode != 0:
        raise FreezeError(f"git {args[0]} failed: {run.stderr.strip()[-300:]}")
    return run.stdout.strip()


def freeze_state(root: Path = ROOT, suite: Path = SUITE) -> dict[str, Any]:
    trees = {}
    for tree in FROZEN_TREES:
        files = tree_files(root, tree)
        trees[tree] = {"sha256": files_digest(files), "files": files}
    return {"trees": trees, "suite_sha256": sha256_file(suite)}


def freeze(root: Path = ROOT, suite: Path = SUITE, out: Path = FREEZE, *, force: bool = False,
           counts: bool = True) -> dict[str, Any]:
    if out.exists() and not force:
        raise FreezeError(f"{out} exists. Refreezing after a run breaks the protocol; pass --force only before any run")
    load_suite(suite, root / "registry" / "skills", counts=counts)
    suite_name = suite.resolve().relative_to(root.resolve()).as_posix()
    if Path(_git(root, "rev-parse", "--show-toplevel")).resolve() != root.resolve():
        raise FreezeError(f"{root} is not the top of a git repository")
    dirty = _git(root, "status", "--porcelain", "--", *FROZEN_TREES, suite_name)
    if dirty:
        raise FreezeError(f"commit these before freezing:\n{dirty}")
    system = _git(root, "log", "-1", "--format=%H", "--", *FROZEN_TREES)
    suite_commit = _git(root, "log", "-1", "--format=%H", "--", suite_name)
    if not system or not suite_commit:
        raise FreezeError("the system and the suite must both be committed")
    run = subprocess.run(["git", "merge-base", "--is-ancestor", system, suite_commit], cwd=root,
                         capture_output=True, timeout=30, check=False)
    if run.returncode != 0 or system == suite_commit:
        raise FreezeError("the last system commit must come before the suite commit")
    data = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **freeze_state(root, suite),
            "git": {"head": _git(root, "rev-parse", "HEAD"), "system_commit": system, "suite_commit": suite_commit},
            "router_config": router_settings(),
            "harness_files": {p.name: sha256_file(p) for p in sorted((root / "benchmarks").glob("*.py"))},
            "python": platform.python_version(), "platform": platform.platform()}
    write_json_atomic(out, data)
    return data


def verify_freeze(root: Path = ROOT, suite: Path = SUITE, path: Path = FREEZE) -> dict[str, Any]:
    """Return the freeze record, or raise FreezeError naming what changed. Every eval script calls this first."""
    try:
        frozen = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FreezeError(f"{path} does not exist: run `python benchmarks/eval_common.py freeze`") from None
    if not suite.exists():
        raise FreezeError(f"{suite} does not exist")
    now, changed = freeze_state(root, suite), []
    for tree in FROZEN_TREES:
        old, new = frozen["trees"][tree]["files"], now["trees"][tree]["files"]
        changed += sorted(n for n in old.keys() | new.keys() if old.get(n) != new.get(n))
    if now["suite_sha256"] != frozen["suite_sha256"]:
        changed.append(suite.name)
    if router_settings() != frozen["router_config"]:
        changed.append("router default settings")
    if changed:
        raise FreezeError("changed since the freeze: " + ", ".join(changed))
    return frozen


# --- statistics --------------------------------------------------------------------------------

def wilson(successes: int, n: int, z: float = 1.959963984540054) -> dict[str, Any]:
    """Wilson 95% interval for a proportion. n = 0 has no rate, not a rate of zero."""
    if not 0 <= successes <= n:
        raise ValueError(f"{successes} of {n} is not a proportion")
    if n == 0:
        return {"rate": None, "low": None, "high": None, "k": 0, "n": 0}
    p, z2 = successes / n, z * z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return {"rate": p, "low": 0.0 if successes == 0 else centre - half,
            "high": 1.0 if successes == n else centre + half, "k": successes, "n": n}


def quantile(values: Sequence[float], q: float) -> float:
    """Linear interpolation between closest ranks."""
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    low = math.floor(pos)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def mean(values: Sequence[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def cluster_bootstrap(clusters: Sequence[T], statistic: Callable[[list[T]], float | None] = mean, *,
                      resamples: int = RESAMPLES, seed: int = SEED) -> dict[str, Any]:
    """Percentile 95% interval, resampling whole clusters (one item per prompt, holding all its runs).

    `statistic` gets a list of clusters. Resamples where it returns None are left out and counted.
    With the default statistic each cluster is one number.
    """
    clusters = list(clusters)
    point = statistic(clusters) if clusters else None
    if point is None:
        return {"estimate": None, "low": None, "high": None, "clusters": len(clusters),
                "resamples": resamples, "undefined": resamples, "seed": seed}
    rng = random.Random(seed)
    values = [statistic(rng.choices(clusters, k=len(clusters))) for _ in range(resamples)]
    defined = [v for v in values if v is not None]
    return {"estimate": point, "low": quantile(defined, 0.025) if defined else None,
            "high": quantile(defined, 0.975) if defined else None, "clusters": len(clusters),
            "resamples": resamples, "undefined": resamples - len(defined), "seed": seed}


# --- overlap -----------------------------------------------------------------------------------

def words(text: str) -> list[str]:
    """Lower-case words. Apostrophes vanish, any other punctuation separates words."""
    return re.sub(r"[\W_]+", " ", re.sub(r"['\u2019]", "", text.lower())).split()


def ngrams(tokens: Sequence[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def char_trigrams(text: str) -> set[str]:
    joined = f"  {' '.join(words(text))} "
    return {joined[i:i + 3] for i in range(len(joined) - 2)}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a or b else 0.0


def _python_strings(path: Path) -> Iterable[str]:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


def overlap_sources(root: Path = ROOT) -> list[tuple[str, str]]:
    """(where, text) for every earlier trigger, description, prompt, test string and docs paragraph."""
    found = []
    for skill_id, meta in read_meta(root / "registry" / "skills").items():
        found.append((f"registry:{skill_id}:description", meta["description"]))
        found += [(f"registry:{skill_id}:{field}", text) for field in ("triggers_positive", "triggers_negative")
                  for text in meta.get(field) or []]
    from bench_tasks import TASKS

    found += [(f"bench_tasks:{task.id}", task.prompt) for task in TASKS]
    for path in sorted((root / "tests" / "router").glob("*.py")):
        found += [(f"tests/router/{path.name}", text) for text in _python_strings(path)]
    for path in sorted((root / "docs").glob("*.md")):
        found += [(f"docs/{path.name}", part) for part in re.split(r"\n\s*\n|\n(?=[-|#] ?)", path.read_text(encoding="utf-8"))]
    return [(where, text) for where, text in found if words(text)]


def overlap_report(prompts: Sequence[tuple[str, str]], sources: Sequence[tuple[str, str]],
                   skill_names: Iterable[str], n: int = 5) -> dict[str, Any]:
    """Shared n-word sequences, closest source by character-trigram Jaccard, and skill names per prompt."""
    grams = [(where, ngrams(words(text), n)) for where, text in sources]
    trigrams = [(where, char_trigrams(text)) for where, text in sources]
    names = {name: words(name) for name in skill_names}
    rows, seen = [], []
    for pid, prompt in prompts:
        tokens = words(prompt)
        mine, shape = ngrams(tokens, n), char_trigrams(prompt)
        shared = [{"source": where, "sequence": " ".join(g)} for where, theirs in grams for g in sorted(mine & theirs)]
        inside = [{"source": f"suite:{other}", "sequence": " ".join(g)} for other, theirs in seen
                  for g in sorted(mine & theirs)]
        best = max(((jaccard(shape, theirs), where) for where, theirs in trigrams), default=(0.0, None))
        named = [name for name, parts in names.items() if tuple(parts) in ngrams(tokens, len(parts))]
        rows.append({"id": pid, "shared_sequences": shared, "shared_within_suite": inside,
                     "max_trigram_jaccard": round(best[0], 4), "closest_source": best[1], "names_skill": named})
        seen.append((pid, mine))
    return {"sequence_words": n, "sources": len(sources), "prompts": rows,
            "violations": sum(bool(r["shared_sequences"]) for r in rows),
            "within_suite": sum(bool(r["shared_within_suite"]) for r in rows),
            "naming": sum(bool(r["names_skill"]) for r in rows),
            "max_trigram_jaccard": max((r["max_trigram_jaccard"] for r in rows), default=0.0)}


def overlap(suite: dict[str, Any], root: Path = ROOT) -> dict[str, Any]:
    # e2e prompts are copies of routing prompts.
    prompts = [(row["id"], row["prompt"]) for part in ("routing", "stress") for row in suite[part]]
    names = {n for i, meta in read_meta(root / "registry" / "skills").items() for n in (i, meta["name"])}
    return overlap_report(prompts, overlap_sources(root), sorted(names))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("freeze", "verify", "validate", "overlap"))
    parser.add_argument("--suite", type=Path, default=SUITE)
    parser.add_argument("--force", action="store_true", help="freeze: replace an existing freeze.json")
    parser.add_argument("--json", type=Path, help="overlap: also write the full report here")
    args = parser.parse_args(argv)
    try:
        if args.command == "freeze":
            data = freeze(suite=args.suite, force=args.force)
            print(f"froze system {data['git']['system_commit'][:12]}, suite {data['git']['suite_commit'][:12]}")
        elif args.command == "verify":
            verify_freeze(suite=args.suite)
            print("tree matches the freeze")
        elif args.command == "validate":
            load_suite(args.suite)
            print("suite is valid")
        else:
            # Counts are not needed to compare wording, so a draft can be checked too.
            report = overlap(load_suite(args.suite, counts=False))
            for row in report["prompts"]:
                for hit in row["shared_sequences"] + row["shared_within_suite"]:
                    print(f"{row['id']}  SHARED \"{hit['sequence']}\"  with {hit['source']}")
                if row["names_skill"]:
                    print(f"{row['id']}  NAMES {', '.join(row['names_skill'])}")
                print(f"{row['id']}  max trigram Jaccard {row['max_trigram_jaccard']:.3f}  {row['closest_source']}")
            print(f"{len(report['prompts'])} prompts against {report['sources']} texts: {report['violations']} share a "
                  f"{report['sequence_words']}-word sequence, {report['within_suite']} share one inside the suite, "
                  f"{report['naming']} name a skill, highest Jaccard {report['max_trigram_jaccard']:.3f}")
            if args.json:
                write_json_atomic(args.json, report)
            return 1 if report["violations"] or report["naming"] else 0
    except (SuiteError, FreezeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
