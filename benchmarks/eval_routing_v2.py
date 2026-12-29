"""Non-destructive Eval A v2 runner: 100% local ONNX multi-stage IR vs frozen v1 baseline.

NEVER modifies `benchmarks/freeze.json` or prints any prompt text from `final_eval_suite.json`.
Computes aggregate metrics only (Hit@1, Acc, Recall@2, MRR@10, FC@2, FC-selected, FPR,
hijack rate, OLS scaling slope b, and latency p50/p95 including stage breakdown) across
N = 30, 300, 3,000, 30,000 and prints a side-by-side Before vs After table.

    python benchmarks/eval_routing_v2.py --sizes 30,300,3000,30000
    python benchmarks/eval_routing_v2.py --sizes 30000 --latency
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

import eval_common as common
import eval_library
import eval_routing as v1
from bench_latency import spread
from router.config import RouterConfig
from router.index import Index
from router.local_ir import build_vector_store, load_vector_store, warm_up_models
from router.hybrid import route_hybrid
from router.workspace import Workspace

BASELINE_RESULTS = BENCH / "eval_routing_results.json"
OUT_RESULTS = BENCH / "eval_routing_v2_results.json"


CACHE_V2_ROOT = common.RUNS / "cache_v2"


def load_or_prepare_library(size: int) -> eval_library.Library:
    """Load an existing library directory WITHOUT letting eval_library.prepare() wipe it."""
    home = eval_library.LIBRARIES / f"n{size}"
    skills = home / "skills"
    rows_path = home / "distractors.json"
    real = sorted(common.REGISTRY.glob("*.md"))
    need_distractors = size - len(real)
    if skills.exists() and len(list(skills.glob("*.md"))) == size:
        if rows_path.exists():
            saved = json.loads(rows_path.read_text(encoding="utf-8"))
            distractors = tuple(
                eval_library.Distractor(**{k: tuple(v) if isinstance(v, list) else v for k, v in row.items()})
                for row in saved
            )
            if len(distractors) == need_distractors:
                return eval_library.Library(size, skills, home / "cache", distractors, {})
        # Regenerate metadata JSON only without deleting intact skill files or v2 caches.
        distractors = eval_library.generate(need_distractors, frozenset(p.stem for p in real))
        from dataclasses import asdict
        common.write_json_atomic(rows_path, [asdict(s) for s in distractors])
        return eval_library.Library(size, skills, home / "cache", distractors, {})
    return eval_library.prepare(size, common.REGISTRY, eval_library.LIBRARIES)


def build_v2_cache(size: int, *, progress: bool = True, memo: dict[str, Any] | None = None,
                   include_body_vecs: bool = False) -> tuple[eval_library.Library, Path, Index, Any]:
    """Ensure the v2 atomic multi-view SQLite index + memmap vector store exist for `size`."""
    library = load_or_prepare_library(size)
    cache_v2 = CACHE_V2_ROOT / f"n{size}"
    cache_v2.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    index = Index.open(library.registry, cache_v2, time.monotonic() + 3600.0, full_scan=False)
    if not index.complete or index.count() != library.size:
        raise RuntimeError(f"v2 index build incomplete for N={size}: complete={index.complete}, count={index.count()}")
    t_idx = time.perf_counter()
    if progress:
        print(f"[N={size:,}] SQLite multi-view index ready ({index.count()} skills) in {t_idx - t0:.1f}s", flush=True)
    max_body = 2 if include_body_vecs else 0
    vec_info = build_vector_store(
        index, library.registry, cache_v2, progress=progress, memo=memo,
        max_body_chunks_per_skill=max_body,
    )
    store = load_vector_store(library.registry, cache_v2, index.digest())
    if store is None:
        raise RuntimeError(f"v2 vector store failed to load for N={size}")
    if progress:
        print(f"[N={size:,}] vector store ready: {vec_info}", flush=True)
    return library, cache_v2, index, store


def run_accuracy_v2(sizes: list[int], *, progress: bool = True) -> dict[str, Any]:
    """Evaluate v2 hybrid pipeline + BM25 proxies across `sizes`. Never prints prompt text."""
    suite = common.load_suite()
    kinds = {i: m.get("kind", "skill") for i, m in common.read_meta(common.REGISTRY).items()}
    prompts = [(name, row) for name in v1.SETS for row in suite[name]]
    empty_ws = Workspace()

    if progress:
        print("Warming up local ONNX models (bge-small-en-v1.5 + ms-marco-MiniLM-L-6-v2 INT8)...", flush=True)
    t_warm = time.perf_counter()
    warm_up_models()
    if progress:
        print(f"Models warm in {time.perf_counter() - t_warm:.2f}s", flush=True)

    rows: list[dict[str, Any]] = []
    origins: dict[str, str] = {}
    latency_by_size: dict[str, Any] = {}
    embed_memo: dict[str, Any] = {}

    for size in sizes:
        library, cache_v2, index, store = build_v2_cache(size, progress=progress, memo=embed_memo)
        origins |= {i: f"registry {kind}" for i, kind in kinds.items()}
        origins |= {s.id: f"synthetic {s.strategy}" for s in library.distractors}
        flat = {name: v1.Bm25(docs) for name, docs in v1.flat_documents(library, common.REGISTRY).items()}

        # One throwaway warm-up query against this size's memmapped arrays.
        route_hybrid("optimize slow query", index, store, empty_ws)

        latencies: list[float] = []
        stage_totals: dict[str, list[float]] = {}
        try:
            for name, item in prompts:
                base = {
                    "set": name, "id": item["id"], "category": item["category"],
                    "gold": item["gold"], "lures": item.get("lures", []), "size": size,
                }
                t0 = time.perf_counter()
                hr = route_hybrid(item["prompt"], index, store, empty_ws)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                latencies.append(elapsed_ms)
                for sk, sv in hr.get("stage_ms", {}).items():
                    stage_totals.setdefault(sk, []).append(sv)

                sg_row = {
                    **base,
                    "system": "skillgate",
                    "ranking": [c["id"] for c in hr["candidates"]],
                    "selected": list(hr["selected"]),
                    "confidence": hr["confidence"],
                    "reason": hr["reason"],
                    "latency_ms": round(elapsed_ms, 2),
                }
                rows.append({**sg_row, **v1.judge_row(sg_row)})
                for system, bm25_idx in flat.items():
                    pr_row = {
                        **base,
                        "system": system,
                        "ranking": [i for i, _ in bm25_idx.search(item["prompt"])],
                    }
                    rows.append({**pr_row, **v1.judge_row(pr_row)})
        finally:
            index.close()

        stage_p50 = {k: round(statistics.median(v), 2) for k, v in stage_totals.items()}
        stage_p95 = {k: round(common.quantile(v, 0.95), 2) for k, v in stage_totals.items()}
        latency_by_size[str(size)] = {
            **spread(latencies),
            "stage_p50_ms": stage_p50,
            "stage_p95_ms": stage_p95,
        }
        if progress:
            ls = latency_by_size[str(size)]
            print(f"[N={size:,}] evaluated {len(prompts)} prompts | warm p50={ls['p50']} ms p95={ls['p95']} ms | stages p50={stage_p50}", flush=True)

    results: dict[str, Any] = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sizes": sizes,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "sets": {},
        "latency_in_eval": latency_by_size,
        # Save only non-prompt rows for aggregate diagnostics.
        "rows": rows,
    }
    for name in v1.SETS:
        mine = [r for r in rows if r["set"] == name]
        if not mine:
            continue
        results["sets"][name] = {
            "metrics": {
                system: {
                    str(size): v1.metrics([r for r in mine if r["system"] == system and r["size"] == size], origins)
                    for size in sizes
                }
                for system in v1.SYSTEMS
            },
            "slopes": v1.slope_table(mine) if len(sizes) > 1 and any(r["gold"] for r in mine) else {},
        }
    return results


def _pct(m: dict[str, Any] | None, key: str = "rate") -> str:
    if not m or m.get(key) is None:
        return "n/a"
    return f"{100 * m[key]:.1f}%"


def _fmt_slope(s: dict[str, Any] | None) -> str:
    if not s:
        return "n/a"
    return f"{s['b']:+.4f} [{s['b_low']:+.4f}, {s['b_high']:+.4f}]"


def print_comparison(after: dict[str, Any], before: dict[str, Any] | None) -> None:
    print("\n" + "=" * 96)
    print("SKILLGATE EVAL A — BEFORE (v1 metadata, no ONNX) vs AFTER (v2 multi-view ONNX hybrid IR)")
    print("=" * 96)
    for name in ("routing", "stress"):
        if name not in after["sets"]:
            continue
        label = "Frozen suite (30 prompts)" if name == "routing" else "Stress set (100 prompts)"
        print(f"\n### {label}")
        print(f"{'N':>7} | {'Metric':<10} | {'v1 Before':>10} | {'v2 After':>10} | {'Delta':>9} | {'BM25 Full':>10}")
        print("-" * 72)
        for size in after["sizes"]:
            sk = str(size)
            a = after["sets"][name]["metrics"]["skillgate"][sk]
            bm = after["sets"][name]["metrics"]["flat-listing"][sk]
            b = (before or {}).get("sets", {}).get(name, {}).get("metrics", {}).get("skillgate", {}).get(sk)
            for label_m, fn in (
                ("Hit@1", lambda m: m["hit1"]["rate"]),
                ("Acc", lambda m: m["acc"]["rate"]),
                ("Recall@2", lambda m: m["recall2"]["estimate"]),
                ("MRR@10", lambda m: m["mrr10"]["estimate"]),
                ("FC@2", lambda m: m["fc2"]["rate"]),
                ("FC-sel", lambda m: m["fc_selected"]["rate"]),
                ("FPR", lambda m: m["fpr"]["rate"]),
                ("Hijack", lambda m: m["hijack"]["rate"]),
                ("Abst+", lambda m: m["abstained_on_positive"]["rate"]),
            ):
                av = fn(a)
                bv = fn(b) if b else None
                bmv = fn(bm) if label_m in ("Hit@1", "Recall@2", "MRR@10", "FC@2", "Hijack") else None
                is_rate = label_m != "MRR@10"
                fmt = (lambda x: f"{100*x:.1f}%") if is_rate else (lambda x: f"{x:.3f}")
                a_s = fmt(av) if av is not None else "n/a"
                b_s = fmt(bv) if bv is not None else "n/a"
                bm_s = fmt(bmv) if bmv is not None else "n/a"
                d_s = (f"{100*(av-bv):+.1f}pp" if is_rate else f"{av-bv:+.3f}") if (av is not None and bv is not None) else "n/a"
                print(f"{size:>7,} | {label_m:<10} | {b_s:>10} | {a_s:>10} | {d_s:>9} | {bm_s:>10}")
            print("-" * 72)

        if after["sets"][name]["slopes"]:
            print(f"\nSlopes (y = a - b ln N; smaller b = flatter scaling):")
            a_hit = after["sets"][name]["slopes"]["skillgate hit1"]
            a_acc = after["sets"][name]["slopes"]["skillgate acc"]
            bm_hit = after["sets"][name]["slopes"]["flat-listing hit1"]
            b_hit = (before or {}).get("sets", {}).get(name, {}).get("slopes", {}).get("skillgate hit1")
            b_acc = (before or {}).get("sets", {}).get(name, {}).get("slopes", {}).get("skillgate acc")
            print(f"  v1 SkillGate Hit@1 b : {_fmt_slope(b_hit)}")
            print(f"  v2 SkillGate Hit@1 b : {_fmt_slope(a_hit)}")
            print(f"  v1 SkillGate Acc   b : {_fmt_slope(b_acc)}")
            print(f"  v2 SkillGate Acc   b : {_fmt_slope(a_acc)}")
            print(f"  BM25 Full-List Hit@1 : {_fmt_slope(bm_hit)}")

    print("\n### Warm Pipeline Latency (in-process, ONNX models & memmap loaded)")
    print(f"{'N':>7} | {'p50 ms':>8} | {'p95 ms':>8} | stage p50 breakdown (ms)")
    print("-" * 80)
    for size in after["sizes"]:
        ls = after["latency_in_eval"][str(size)]
        print(f"{size:>7,} | {ls['p50']:>8.1f} | {ls['p95']:>8.1f} | {ls['stage_p50_ms']}")


def summarize_failures_aggregate(after: dict[str, Any]) -> None:
    """Print ONLY aggregate failure counts by category & size (zero prompt text printed)."""
    print("\n### Aggregate Outcome Breakdown at Largest N")
    size = max(after["sizes"])
    for name in ("routing", "stress"):
        if name not in after["sets"]:
            continue
        m = after["sets"][name]["metrics"]["skillgate"][str(size)]
        print(f"\n{name} @ N={size:,}:")
        for cat, info in m["by_category"].items():
            print(f"  {cat:<16} n={info['n']:>3} hit1={info['hit1']} outcomes={info['outcomes']}")
        h = m["hijack"]
        print(f"  hijack origins: {h.get('by_origin', {})} distinct_wrong={h.get('distinct_wrong_skills', 0)}")


def run_daemon_latency_check(size: int) -> dict[str, Any]:
    """Measure warm `skillgate serve` daemon request latency (p50/p95) at `size`."""
    from skillgate import daemon_client

    library, cache_v2, index, _ = build_v2_cache(size, progress=True)
    index.close()
    suite = common.load_suite()
    prompts = [row["prompt"] for row in suite["routing"]]
    with tempfile.TemporaryDirectory(prefix="sg_v2_daemon_", ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        empty = work / "empty"
        home = work / "home"
        empty.mkdir()
        home.mkdir()
        env = {
            **os.environ,
            "PYTHONPATH": str(SRC),
            "SKILLGATE_HOME": str(home),
            "SKILLGATE_REGISTRY": str(library.registry),
            "SKILLGATE_CACHE_DIR": str(cache_v2),
            "SKILLGATE_LOG_DIR": str(work / "logs"),
            "SKILLGATE_STATE_DIR": str(work / "state"),
            "SKILLGATE_EMBEDDINGS": "local",
            "SKILLGATE_RERANKER": "local",
        }
        with v1.environment(env), v1.running_daemon(env, work) as client:
            # Warm-up request
            client.route(prompts[0], str(empty))
            wall = []
            failures = Counter()
            for i in range(60):
                t0 = time.perf_counter()
                reply = client.route(prompts[i % len(prompts)], str(empty))
                elapsed = (time.perf_counter() - t0) * 1000.0
                if reply is None or not reply.get("ok"):
                    failures["failed"] += 1
                else:
                    wall.append(elapsed)
            res = {**spread(wall), "failures": dict(failures)}
            print(f"[daemon N={size:,}] n={res['n']} p50={res['p50']} ms p95={res['p95']} ms failures={res['failures']}", flush=True)
            return res


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", type=eval_library.parse_sizes, default=(30, 300, 3000, 30000))
    parser.add_argument("--daemon-latency", action="store_true", help="also measure warm daemon latency at largest N")
    args = parser.parse_args()

    before = json.loads(BASELINE_RESULTS.read_text(encoding="utf-8")) if BASELINE_RESULTS.exists() else None
    after = run_accuracy_v2(list(args.sizes))
    if args.daemon_latency:
        after["daemon_latency"] = run_daemon_latency_check(max(args.sizes))
    print_comparison(after, before)
    summarize_failures_aggregate(after)
    common.write_json_atomic(OUT_RESULTS, after)
    print(f"\nSaved {OUT_RESULTS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
