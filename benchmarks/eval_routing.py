"""Eval A: offline routing at N = 30, 300, 3,000 and 30,000 skills, on the frozen suite.

    python benchmarks/eval_library.py               build the libraries once (minutes at 30,000)
    python benchmarks/eval_routing.py               accuracy at every size
    python benchmarks/eval_routing.py --latency     latency at every size, on an idle machine
    python benchmarks/eval_routing.py --dry-run     check the freeze, suite and libraries; route nothing
    python benchmarks/eval_routing.py --rehearse S  run fixture suite S, print timings only, save nothing

Systems
  skillgate         the shipped route(). Its top 10 is rebuilt with the router's own functions and must
                    agree with route()'s five candidates, ids and scores, on every prompt.
  flat-description  BM25 over name and description.
  flat-listing      BM25 over the skill listing Arm A puts in front of Claude.
The flat systems are offline proxies for routing on flat metadata. They are not Claude Code. They share
SkillGate's stop words and suffix stemmer, but none of its synonyms or concepts, and they never abstain.
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from array import array
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import eval_common as common
import eval_library
from bench_arms import hook_commands, install_arm_b, read_registry
from bench_latency import split_command, spread
from bench_proc import child_env, kill_tree, run_bounded
from bench_score import read_routes

RESULTS = common.BENCH / "eval_routing_results.json"
PLOT = common.BENCH / "scaling_curve.svg"
SYSTEMS = ("skillgate", "flat-description", "flat-listing")
SETS = ("routing", "stress")
DEPTH = 10
LATENCY_SAMPLES, COLD_SAMPLES = 60, 5
HOOK_TIMEOUT, DAEMON_START, DAEMON_LIFE = 20, 180, 900


class InvalidRun(RuntimeError):
    """The router did not produce a real decision, so the whole run says nothing."""


# --- flat proxies ------------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _term(word: str) -> str | None:
    from router.text import STOPWORDS, _stem  # suffix stripping only; synonyms live in stem()

    return None if word in STOPWORDS else _stem(word)


def terms(text: str) -> list[str]:
    return [t for t in map(_term, common.words(text)) if t]


class Bm25:
    """Okapi BM25 (k1 = 1.2, b = 0.75, idf = ln(1 + (N - df + 0.5) / (df + 0.5))) on an inverted index."""

    def __init__(self, documents: Iterable[tuple[str, str]], k1: float = 1.2, b: float = 0.75):
        self.ids: list[str] = []
        lengths = array("I")
        self.postings: dict[str, tuple[array, array]] = defaultdict(lambda: (array("I"), array("I")))
        for number, (doc_id, text) in enumerate(documents):
            self.ids.append(doc_id)
            tokens = terms(text)
            lengths.append(len(tokens))
            for term, count in Counter(tokens).items():
                docs, counts = self.postings[term]
                docs.append(number)
                counts.append(count)
        average = sum(lengths) / len(lengths) if lengths else 1.0
        self.k1 = k1
        self.norm = [k1 * (1 - b + b * n / (average or 1.0)) for n in lengths]
        # Ties are broken by a hash, so neither real nor synthetic ids gain from their spelling.
        self.tie = [hashlib.sha256(f"{common.SEED}:{i}".encode()).digest() for i in self.ids]

    def search(self, query: str, limit: int = DEPTH) -> list[tuple[str, float]]:
        """Best first. Documents that share no term with the query are never returned."""
        scores: dict[int, float] = defaultdict(float)
        for term, times in Counter(terms(query)).items():
            if term not in self.postings:
                continue
            docs, counts = self.postings[term]
            idf = math.log(1 + (len(self.ids) - len(docs) + 0.5) / (len(docs) + 0.5))
            for doc, count in zip(docs, counts):
                scores[doc] += times * idf * count * (self.k1 + 1) / (count + self.norm[doc])
        best = heapq.nsmallest(limit, scores.items(), key=lambda item: (-round(item[1], 9), self.tie[item[0]]))
        return [(self.ids[doc], score) for doc, score in best]


def flat_documents(library: eval_library.Library, registry: Path) -> dict[str, list[tuple[str, str]]]:
    names = {i: meta["name"] for i, meta in common.read_meta(registry).items()}
    skills = [*read_registry(registry), *library.distractors]
    names |= {s.id: s.name for s in library.distractors}
    return {"flat-description": [(s.id, f"{names[s.id]}\n{s.description}") for s in skills],
            # Claude Code lists a skill as its name, which is the id here, and then the description.
            "flat-listing": [(s.id, f"{s.id}: {s.listing()}") for s in skills]}


# --- skillgate ---------------------------------------------------------------------------------

def check_result(result: Any, prompt_id: str) -> None:
    if "router error" in result.reason:
        raise InvalidRun(f"{prompt_id}: {result.reason}")
    if "still being built" in result.reason:
        raise InvalidRun(f"{prompt_id}: the index is incomplete")


class SkillGate:
    def __init__(self, library: eval_library.Library, cwd: Path, logs: Path):
        from router.index import Index

        self.library, self.cwd = library, cwd
        self.config = common.router_config(library.registry, library.cache, logs)
        self.index = Index.open(library.registry, library.cache, time.monotonic() + 60)
        if not self.index.complete or self.index.count() != library.size:
            raise InvalidRun(f"the N = {library.size} index is incomplete")

    def close(self) -> None:
        self.index.close()

    def ranking(self, prompt: str) -> list[tuple[str, float]]:
        """The router's candidate order without its cut at five. Same calls as router.engine._route."""
        from router.scoring import analyze, correct_spelling, rank
        from router.workspace import Workspace, inspect_workspace

        query = analyze(prompt)
        if not query.terms:
            return []
        correct_spelling(query, self.index)
        lexical = self.index.search(query.terms)
        workspace = inspect_workspace(self.cwd, time.monotonic() + 5) if lexical else Workspace()
        return [(s.id, s.score) for s in rank(query, self.index, workspace, {}, lexical)[:DEPTH]]

    def run(self, prompt_id: str, prompt: str) -> dict[str, Any]:
        from router import route
        from router.workspace import Workspace

        result = route(prompt, self.cwd, registry_dir=self.library.registry, config=self.config)
        check_result(result, prompt_id)
        if result.workspace_signals not in ({}, Workspace().signals()):
            raise InvalidRun(f"{prompt_id}: the workspace is not empty: {result.workspace_signals}")
        ranked = self.ranking(prompt)
        rebuilt = [{"id": i, "score": round(score, 4)} for i, score in ranked[:5]]
        if rebuilt != result.candidates:
            raise InvalidRun(f"{prompt_id}: the rebuilt ranking {rebuilt} differs from route() {result.candidates}")
        return {"ranking": [i for i, _ in ranked], "selected": list(result.selected_skills),
                "confidence": result.confidence, "reason": result.reason, "injected_tokens": result.injected_tokens}


# --- metrics -----------------------------------------------------------------------------------

def gini(counts: Sequence[int]) -> float | None:
    """0 = every wrong skill was picked equally often; towards 1 = a few take nearly all."""
    if not counts:
        return None
    ordered, n = sorted(counts), len(counts)
    return sum((2 * i - n - 1) * c for i, c in enumerate(ordered, 1)) / (n * sum(ordered))


def judge_row(row: dict[str, Any]) -> dict[str, Any]:
    """Per-prompt outcomes. `first` is what the system would act on: the selection, or rank 1 for the proxies."""
    gold, ranking = set(row["gold"]), row["ranking"]
    chosen = row["selected"] if row["system"] == "skillgate" else ranking[:1]
    out: dict[str, Any] = {"first": chosen[0] if chosen else None}
    if gold:
        rank = next((i for i, s in enumerate(ranking, 1) if s in gold), None)
        out |= {"gold_rank": rank, "hit1": int(rank == 1), "recall2": len(gold & set(ranking[:2])) / len(gold),
                "rr10": 1 / rank if rank else 0.0,
                "outcome": "none" if not chosen else "correct" if chosen[0] in gold else "hijack"}
        if len(gold) > 1:
            out["fc2"] = int(gold <= set(ranking[:2]))
        if row["system"] == "skillgate":
            out["all_gold_selected"] = int(gold <= set(row["selected"]))
    elif row["system"] == "skillgate":
        out["outcome"] = "false_positive" if chosen else "abstained"
    else:
        out["outcome"] = "n/a"
    return out


def hijack_detail(rows: list[dict[str, Any]], origins: dict[str, str]) -> dict[str, Any]:
    wrong = [r for r in rows if r["outcome"] == "hijack"]
    counts = Counter(r["first"] for r in wrong)
    top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return {**common.wilson(len(wrong), len(rows)), "errors": len(wrong), "distinct_wrong_skills": len(counts),
            "top3_share": sum(c for _, c in top[:3]) / len(wrong) if wrong else None, "gini": gini(list(counts.values())),
            "by_origin": dict(Counter(origins[r["first"]] for r in wrong)),
            "by_labelled_lure": sum(r["first"] in r["lures"] for r in wrong),
            "wrong_skills": [{"id": i, "count": c, "origin": origins[i]} for i, c in top]}


def metrics(rows: list[dict[str, Any]], origins: dict[str, str], resamples: int = common.RESAMPLES) -> dict[str, Any]:
    """All metrics for one system, one prompt set and one library size."""
    system = rows[0]["system"]
    positive, negative = [r for r in rows if r["gold"]], [r for r in rows if not r["gold"]]
    multi = [r for r in positive if len(r["gold"]) > 1]

    def share(chosen: list[dict[str, Any]], test) -> dict[str, Any]:
        return common.wilson(sum(bool(test(r)) for r in chosen), len(chosen))

    out = {
        "n_positive": len(positive), "n_multi": len(multi), "n_negative": len(negative),
        "hit1": share(positive, lambda r: r["hit1"]),
        "recall2": common.cluster_bootstrap([r["recall2"] for r in positive], resamples=resamples),
        "mrr10": common.cluster_bootstrap([r["rr10"] for r in positive], resamples=resamples),
        "fc2": share(multi, lambda r: r["fc2"]),
        "hijack": hijack_detail(positive, origins),
        "by_category": {},
    }
    if system == "skillgate":
        out |= {"acc": share(positive, lambda r: r["outcome"] == "correct"),
                "fc_selected": share(multi, lambda r: r["all_gold_selected"]),
                "all_gold_selected": share(positive, lambda r: r["all_gold_selected"]),
                "abstained_on_positive": share(positive, lambda r: r["outcome"] == "none"),
                "fpr": share(negative, lambda r: r["outcome"] == "false_positive"),
                "abstention_accuracy": share(negative, lambda r: r["outcome"] == "abstained")}
    else:  # no abstention: not a false positive rate of 0 or 1, but no rate at all
        out |= {"acc": None, "fc_selected": None, "all_gold_selected": None, "abstained_on_positive": None,
                "fpr": None, "abstention_accuracy": None}
    for category in dict.fromkeys(r["category"] for r in rows):
        out["by_category"][category] = {"n": sum(r["category"] == category for r in rows), "hit1": sum(
            r.get("hit1", 0) for r in rows if r["category"] == category) if category != "negative" else None,
            "outcomes": dict(Counter(r["outcome"] for r in rows if r["category"] == category))}
    return out


def prompt_slopes(outcomes: dict[int, dict[str, float]]) -> tuple[list[float], list[float]]:
    """Per prompt: b of the least-squares line y = a - b ln N, and the mean of y.

    OLS is linear in y, so the b of the averaged curve is the average of these, for any resample.
    """
    sizes = sorted(outcomes)
    if len(sizes) < 2:
        raise ValueError("a slope needs at least two library sizes")
    x = [math.log(n) for n in sizes]
    centre = math.fsum(x) / len(x)
    spread_x = math.fsum((v - centre) ** 2 for v in x)
    prompts = list(outcomes[sizes[0]])
    # Rounded so that a flat line is exactly 0 and not -1e-17, which would print as a negative slope.
    slopes = [round(-math.fsum((v - centre) * outcomes[n][p] for v, n in zip(x, sizes)) / spread_x, 12) + 0.0 for p in prompts]
    return slopes, [math.fsum(outcomes[n][p] for n in sizes) / len(sizes) for p in prompts]


def fit(outcomes: dict[int, dict[str, float]], resamples: int = common.RESAMPLES) -> dict[str, Any]:
    slopes, means = prompt_slopes(outcomes)
    sizes = sorted(outcomes)
    b = common.cluster_bootstrap(slopes, resamples=resamples)
    centre = math.fsum(math.log(n) for n in sizes) / len(sizes)
    return {"a": common.mean(means) + b["estimate"] * centre, "b": b["estimate"], "b_low": b["low"], "b_high": b["high"],
            "sizes": sizes, "n_prompts": len(slopes), "resamples": resamples, "seed": common.SEED}


def slope_table(rows: list[dict[str, Any]], resamples: int = common.RESAMPLES) -> dict[str, Any]:
    """Fits per system, and the paired difference to skillgate's Hit@1 slope (positive: the proxy falls faster)."""
    def outcomes(system: str, value) -> dict[int, dict[str, float]]:
        found: dict[int, dict[str, float]] = defaultdict(dict)
        for r in rows:
            if r["system"] == system and r["gold"]:
                found[r["size"]][r["id"]] = value(r)
        return found

    hit = {system: outcomes(system, lambda r: r["hit1"]) for system in SYSTEMS}
    table = {"skillgate acc": fit(outcomes("skillgate", lambda r: float(r["outcome"] == "correct")), resamples)}
    table |= {f"{system} hit1": fit(hit[system], resamples) for system in SYSTEMS}
    own = prompt_slopes(hit["skillgate"])[0]
    for system in SYSTEMS[1:]:
        other = prompt_slopes(hit[system])[0]
        gap = common.cluster_bootstrap([o - s for o, s in zip(other, own)], resamples=resamples)
        table[f"{system} hit1"]["b_minus_skillgate_hit1"] = {k: gap[k] for k in ("estimate", "low", "high")}
    return table


# --- accuracy run ------------------------------------------------------------------------------

def run_accuracy(suite: dict[str, Any], sizes: Sequence[int], *, registry: Path = common.REGISTRY,
                 libraries: Path = eval_library.LIBRARIES, resamples: int = common.RESAMPLES) -> dict[str, Any]:
    kinds = {i: m.get("kind", "skill") for i, m in common.read_meta(registry).items()}
    prompts = [(name, row) for name in SETS for row in suite[name]]
    rows, origins, info = [], {}, {}
    with tempfile.TemporaryDirectory(prefix="eval_routing_") as temp:  # outside any project
        cwd = Path(temp) / "empty"
        cwd.mkdir()
        for size in sizes:
            start = time.perf_counter()
            library = eval_library.prepare(size, registry, libraries)
            origins |= {i: f"registry {kind}" for i, kind in kinds.items()}
            origins |= {s.id: f"synthetic {s.strategy}" for s in library.distractors}
            ready = time.perf_counter()
            flat = {name: Bm25(docs) for name, docs in flat_documents(library, registry).items()}
            built = time.perf_counter()
            gate = SkillGate(library, cwd, Path(temp) / "logs")
            try:
                for name, item in prompts:
                    base = {"set": name, "id": item["id"], "category": item["category"], "gold": item["gold"],
                            "lures": item.get("lures", []), "size": size}
                    found = [{**base, "system": "skillgate", **gate.run(item["id"], item["prompt"])}]
                    found += [{**base, "system": system, "ranking": [i for i, _ in index.search(item["prompt"])]}
                              for system, index in flat.items()]
                    rows += [{**row, **judge_row(row)} for row in found]
            finally:
                gate.close()
            info[str(size)] = {"index": library.index, "synthetic": len(library.distractors),
                               "strategies": dict(Counter(s.strategy for s in library.distractors)),
                               "seconds": {"library": round(ready - start, 1), "bm25_indexes": round(built - ready, 1),
                                           "prompts": round(time.perf_counter() - built, 1)}}
    results = {"sets": {}, "libraries": info, "rows": rows}
    for name in SETS:
        mine = [r for r in rows if r["set"] == name]
        if not mine:
            continue
        results["sets"][name] = {
            "metrics": {system: {str(size): metrics([r for r in mine if r["system"] == system and r["size"] == size],
                                                    origins, resamples) for size in sizes} for system in SYSTEMS},
            "slopes": slope_table(mine, resamples) if len(sizes) > 1 and any(r["gold"] for r in mine) else {}}
    return results


# --- latency -----------------------------------------------------------------------------------

@contextmanager
def environment(values: dict[str, str]) -> Iterator[None]:
    """The daemon client reads its settings from this process's environment."""
    saved = dict(os.environ)
    try:
        for name in [n for n in os.environ if n.startswith("SKILLGATE_")]:
            del os.environ[name]
        os.environ.update({k: v for k, v in values.items() if k.startswith("SKILLGATE_")})
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


@contextmanager
def running_daemon(env: dict[str, str], work: Path) -> Iterator[Any]:
    """`skillgate serve` with its own home. Yields the client module; the process tree is always killed."""
    from skillgate import daemon_client

    group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True})
    with (work / "daemon.log").open("wb") as log:
        proc = subprocess.Popen([sys.executable, "-m", "skillgate.cli", "serve", "--idle-minutes", "10"], cwd=work, env=env,
                                stdin=subprocess.DEVNULL, stdout=log, stderr=log, **group)
        timer = threading.Timer(DAEMON_LIFE, kill_tree, [proc])
        timer.daemon = True
        timer.start()
        try:
            deadline = time.monotonic() + DAEMON_START
            while not (daemon_client.call("status") or {}).get("ok"):
                if proc.poll() is not None or time.monotonic() > deadline:
                    detail = (work / "daemon.log").read_text(encoding="utf-8", errors="replace")[-400:]
                    raise RuntimeError(f"the daemon did not start: {detail}")
                time.sleep(0.1)
            yield daemon_client
        finally:
            timer.cancel()
            daemon_client.call("stop")
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
            kill_tree(proc)


def time_hook(command: list[str], prompts: Sequence[str], samples: int, env: dict[str, str], work: Path, ws: Path,
              served=None) -> dict[str, Any]:
    """Fresh hook processes. A sample counts only if the hook really routed, and through the daemon if `served`
    (a function returning the daemon's request count) is given."""
    logs, wall, failures = Path(env["SKILLGATE_LOG_DIR"]), [], Counter()
    for i in range(samples):
        session = str(uuid.uuid4())
        payload = {"session_id": session, "prompt_id": str(uuid.uuid4()), "cwd": str(ws),
                   "hook_event_name": "UserPromptSubmit", "prompt": prompts[i % len(prompts)]}
        before = served() if served else None
        run = run_bounded(command, cwd=ws, env=env, stdin=json.dumps(payload), stdout_path=work / "hook.out",
                          stderr_path=work / "hook.err", timeout=HOOK_TIMEOUT)
        rows = read_routes(logs, session)
        if run.timed_out:
            failures["timeout"] += 1
        elif run.returncode != 0 or not rows:
            failures["no route logged"] += 1
        elif "router error" in rows[-1]["reason"] or "still being built" in rows[-1]["reason"]:
            failures["no valid decision"] += 1
        elif served and served() != before + 1:
            failures["fell back to in-process routing"] += 1
        else:
            wall.append(run.wall_ms)
    return {**spread(wall), "failures": dict(failures)}


def run_latency(suite: dict[str, Any], sizes: Sequence[int], *, registry: Path = common.REGISTRY,
                libraries: Path = eval_library.LIBRARIES, samples: int = LATENCY_SAMPLES,
                cold_samples: int = COLD_SAMPLES) -> dict[str, Any]:
    """Milliseconds at each N, on the 30 routing prompts in turn."""
    from router import route

    prompts = [row["prompt"] for row in suite["routing"]]
    out: dict[str, Any] = {}
    for size in sizes:
        library = eval_library.prepare(size, registry, libraries)
        with tempfile.TemporaryDirectory(prefix="eval_latency_", ignore_cleanup_errors=True) as temp:
            work = Path(temp)
            ws, empty, home = work / "ws", work / "empty", work / "home"
            for folder in (ws, empty, home):
                folder.mkdir()
            config = common.router_config(library.registry, library.cache, work / "logs")
            check_result(route(prompts[0], empty, config=config), "warm-up")
            warm = []
            for i in range(samples):
                start = time.perf_counter()
                result = route(prompts[i % len(prompts)], empty, config=config)
                warm.append((time.perf_counter() - start) * 1000)
                check_result(result, f"latency sample {i}")
            row = {"in_process_warm": {**spread(warm), "failures": {}}}

            cold, incomplete = [], 0
            for i in range(cold_samples):
                fresh = common.router_config(library.registry, work / f"cold{i}", work / "logs")
                start = time.perf_counter()
                result = route(prompts[i % len(prompts)], empty, config=fresh)
                cold.append((time.perf_counter() - start) * 1000)
                if "router error" in result.reason:
                    raise InvalidRun(f"cold sample {i}: {result.reason}")
                incomplete += "still being built" in result.reason
            row["cold_cache_first_route"] = {**spread(cold), "failures": {}, "index_incomplete": incomplete,
                                             "note": "empty index cache, modules loaded, OS file cache warm"}

            install_arm_b(ws, child_env())  # needs the real home, so before the isolated one is set
            command = split_command(hook_commands(ws, "UserPromptSubmit")[0])
            env = child_env(**common.router_env(), SKILLGATE_HOME=str(home), SKILLGATE_REGISTRY=str(library.registry),
                            SKILLGATE_CACHE_DIR=str(library.cache), SKILLGATE_LOG_DIR=str(work / "logs"),
                            SKILLGATE_STATE_DIR=str(work / "state"))
            row["hook_fresh_process"] = time_hook(command, prompts, samples, env, work, ws)
            try:
                import skillgate.daemon  # noqa: F401
            except ImportError:
                row["hook_via_daemon"] = row["daemon_request"] = "not available"
            else:
                with environment(env), running_daemon(env, work) as client:
                    row["hook_via_daemon"] = time_hook(command, prompts, samples, env, work, ws,
                                                       served=lambda: client.call("status")["served"])
                    wall, failures = [], Counter()
                    for i in range(samples):
                        start = time.perf_counter()
                        reply = client.route(prompts[i % len(prompts)], str(empty))
                        elapsed = (time.perf_counter() - start) * 1000
                        if reply is None:
                            failures["no reply"] += 1
                        else:
                            check_result(argparse.Namespace(**reply["result"]), f"daemon sample {i}")
                            wall.append(elapsed)
                    row["daemon_request"] = {**spread(wall), "failures": dict(failures)}
        out[str(size)] = row
        print(f"latency N = {size} done", flush=True)
    return {"unit": "ms", "measured_at": now(), "cpu_count": os.cpu_count(), "platform": platform.platform(),
            "python": platform.python_version(), "sizes": out}


# --- output ------------------------------------------------------------------------------------

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def percent(value: dict[str, Any] | None, key: str = "rate") -> str:
    return "n/a" if value is None or value.get(key) is None else f"{100 * value[key]:.1f}%"


def tables(results: dict[str, Any]) -> str:
    lines = []
    for name, part in results["sets"].items():
        first = next(iter(part["metrics"]["skillgate"].values()))
        lines += ["", f"== {name}: {first['n_positive']} prompts with gold ({first['n_multi']} multi), {first['n_negative']} negative ==",
                  f"{'system':<17}{'N':>7}{'Acc':>8}{'Hit@1':>8}{'R@2':>8}{'MRR@10':>8}{'FC@2':>8}{'FC-sel':>8}{'abst+':>8}"
                  f"{'hijack':>8}{'errors':>7}{'top3':>8}{'gini':>6}{'FPR':>8}"]
        for system, sizes in part["metrics"].items():
            for size, m in sizes.items():
                h = m["hijack"]
                lines.append(
                    f"{system:<17}{size:>7}{percent(m['acc']):>8}{percent(m['hit1']):>8}{percent(m['recall2'], 'estimate'):>8}"
                    f"{'n/a' if m['mrr10']['estimate'] is None else format(m['mrr10']['estimate'], '.3f'):>8}{percent(m['fc2']):>8}"
                    f"{percent(m['fc_selected']):>8}{percent(m['abstained_on_positive']):>8}{percent(h):>8}{h['errors']:>7}"
                    f"{'n/a' if h['top3_share'] is None else format(100 * h['top3_share'], '.1f') + '%':>8}"
                    f"{'n/a' if h['gini'] is None else format(h['gini'], '.2f'):>6}{percent(m['fpr']):>8}")
        for label, s in part["slopes"].items():
            gap = s.get("b_minus_skillgate_hit1")
            extra = f"   minus skillgate hit1: {gap['estimate']:+.4f} [{gap['low']:+.4f}, {gap['high']:+.4f}]" if gap else ""
            lines.append(f"slope {label:<22} a = {s['a']:.3f}  b = {s['b']:+.4f} [{s['b_low']:+.4f}, {s['b_high']:+.4f}]{extra}")
    if results.get("latency"):
        lines.append(latency_table(results["latency"]))
    return "\n".join(lines)


def latency_table(latency: dict[str, Any]) -> str:
    lines = ["", "== latency, ms ==", f"{'path':<24}{'N':>7}{'n':>5}{'p50':>9}{'p95':>9}  failures"]
    for size, row in latency["sizes"].items():
        for path, v in row.items():
            if isinstance(v, str):
                lines.append(f"{path:<24}{size:>7}  {v}")
            else:
                note = f"  index incomplete in {v['index_incomplete']}" if v.get("index_incomplete") else ""
                lines.append(f"{path:<24}{size:>7}{v['n']:>5}{v['p50'] if v['p50'] is not None else 'n/a':>9}"
                             f"{v['p95'] if v['p95'] is not None else 'n/a':>9}  {v['failures'] or 0}{note}")
    return "\n".join(lines)


SERIES = (("skillgate", "acc", "SkillGate, shipped decision (Acc)", "#1f5fbf", ""),
          ("skillgate", "hit1", "SkillGate ranking (Hit@1)", "#1f5fbf", "5 4"),
          ("flat-description", "hit1", "BM25, name and description (Hit@1)", "#b4530a", ""),
          ("flat-listing", "hit1", "BM25, full listing (Hit@1)", "#3d7a3a", ""))


def plot(results: dict[str, Any]) -> str:
    """Accuracy against N on a log axis, one panel per prompt set, with 95% Wilson intervals."""
    width, height, left, top, gap = 400, 260, 56, 56, 70
    panels = list(results["sets"].items())
    total = left + len(panels) * (width + gap)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {top + height + 130}" font-family="system-ui, sans-serif" '
           f'font-size="12" fill="#222"><title>Routing accuracy by library size</title>'
           f'<rect width="100%" height="100%" fill="#fff"/>']
    for number, (name, part) in enumerate(panels):
        x0 = left + number * (width + gap)
        sizes = [int(n) for n in part["metrics"]["skillgate"]]
        low, high = math.log(min(sizes)), math.log(max(sizes))
        n = next(iter(part["metrics"]["skillgate"].values()))["n_positive"]

        def x(size: int) -> float:
            return x0 + 14 + (width - 28) * ((math.log(size) - low) / (high - low) if high > low else 0.5)

        def y(rate: float) -> float:
            return top + height * (1 - rate)

        out.append(f'<text x="{x0}" y="{top - 20}" font-size="14" font-weight="600">{name} prompts (n = {n} with gold)</text>')
        for tick in range(0, 101, 25):
            out.append(f'<line x1="{x0}" x2="{x0 + width}" y1="{y(tick / 100):.1f}" y2="{y(tick / 100):.1f}" stroke="#ddd"/>'
                       f'<text x="{x0 - 8}" y="{y(tick / 100) + 4:.1f}" text-anchor="end">{tick}%</text>')
        out += [f'<text x="{x(s):.1f}" y="{top + height + 20}" text-anchor="middle">{s:,}</text>' for s in sizes]
        out.append(f'<text x="{x0 + width / 2}" y="{top + height + 40}" text-anchor="middle">skills in the library (log scale)</text>')
        for index, (system, metric, _, colour, dash) in enumerate(SERIES):
            points = [(x(int(size)) + 3 * (index - 1.5), m[metric]) for size, m in part["metrics"][system].items()]
            points = [(px, v) for px, v in points if v and v["rate"] is not None]
            path = " ".join(f"{px:.1f},{y(v['rate']):.1f}" for px, v in points)
            out += [f'<line x1="{px:.1f}" x2="{px:.1f}" y1="{y(v["low"]):.1f}" y2="{y(v["high"]):.1f}" stroke="{colour}" opacity="0.35"/>'
                    for px, v in points]
            out.append(f'<polyline points="{path}" fill="none" stroke="{colour}" stroke-width="2" stroke-dasharray="{dash}"/>')
            out += [f'<circle cx="{px:.1f}" cy="{y(v["rate"]):.1f}" r="3" fill="{colour}"/>' for px, v in points]
    for index, (_, _, label, colour, dash) in enumerate(SERIES):
        lx, ly = left + (index % 2) * 300, top + height + 70 + 22 * (index // 2)
        out.append(f'<line x1="{lx}" x2="{lx + 28}" y1="{ly}" y2="{ly}" stroke="{colour}" stroke-width="2" stroke-dasharray="{dash}"/>'
                   f'<text x="{lx + 36}" y="{ly + 4}">{label}</text>')
    return "\n".join([*out, "</svg>", ""])


def stamp(frozen: dict[str, Any]) -> dict[str, Any]:
    generator = common.sha256_file(Path(eval_library.__file__))
    return {"git": frozen["git"], "suite_sha256": frozen["suite_sha256"], "library_generator_sha256": generator,
            # False means the padding changed after the freeze, which the report must list as a deviation.
            "library_generator_as_frozen": frozen["harness_files"].get("eval_library.py") == generator,
            "trees": {tree: v["sha256"] for tree, v in frozen["trees"].items()}, "router_config": frozen["router_config"]}


def saved(path: Path, freeze: dict[str, Any]) -> dict[str, Any]:
    """Earlier results of the same freeze; the accuracy and latency steps each keep the other's part."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if data.get("freeze") == freeze else {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sizes", type=eval_library.parse_sizes, default=eval_library.SIZES)
    parser.add_argument("--latency", action="store_true", help="measure latency instead of accuracy")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--rehearse", type=Path, metavar="SUITE", help="time a fixture suite; its results are discarded")
    args = parser.parse_args(argv)
    step = run_latency if args.latency else run_accuracy
    try:
        if args.rehearse:
            if args.rehearse.resolve() == common.SUITE.resolve():
                parser.error("--rehearse is for fixtures, not for the frozen suite")
            start = time.perf_counter()
            results = step(common.load_suite(args.rehearse, counts=False), args.sizes)
            for size, info in results.get("libraries", {}).items():
                print(f"N = {size}: seconds {info['seconds']}")
            if args.latency:
                print(latency_table(results))
            print(f"total {time.perf_counter() - start:.1f} s; accuracy is not shown and nothing was saved")
            return 0
        problems = []
        try:
            frozen = common.verify_freeze()
        except common.FreezeError as error:
            frozen, problems = None, [str(error)]
        try:
            suite = common.load_suite()
        except common.SuiteError as error:
            suite = None
            problems.append(str(error))
        if args.dry_run:
            for size in args.sizes:
                marker = eval_library.LIBRARIES / f"n{size}" / "ready.json"
                ready = marker.exists() and json.loads(marker.read_text(encoding="utf-8"))["key"] == eval_library.build_key(size, common.REGISTRY)
                print(f"N = {size}: library {'ready' if ready else 'will be built first'}")
            print("\n".join(problems) or "freeze and suite are fine; nothing was routed")
            return 1 if problems else 0
        if problems:
            raise common.FreezeError("; ".join(problems))
        freeze = stamp(frozen)
        if not freeze["library_generator_as_frozen"]:
            print("warning: eval_library.py changed since the freeze; the report must list this", file=sys.stderr)
        whole = tuple(args.sizes) == eval_library.SIZES
        # A partial run never replaces the full results.
        target, picture = (RESULTS, PLOT) if whole else (common.RUNS / "eval_routing_partial.json", common.RUNS / "scaling_curve_partial.svg")
        old = saved(target, freeze)
        part = step(suite, args.sizes)
        common.verify_freeze()  # nothing may have changed while running
        if args.latency:
            results = {**old, "freeze": freeze, "latency": part}
            print(latency_table(part))
        else:
            results = {"official": whole, "created_at": now(), "seed": common.SEED,
                       "sizes": list(args.sizes), "python": platform.python_version(), "freeze": freeze, **part}
            if "latency" in old:
                results["latency"] = old["latency"]
            print(tables(results))
            picture.write_text(plot(results), encoding="utf-8", newline="\n")
        common.write_json_atomic(target, results)
        print(f"\nwrote {target}")
        return 0
    except (common.FreezeError, common.SuiteError, InvalidRun) as error:
        print(f"stopped, no results written: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
