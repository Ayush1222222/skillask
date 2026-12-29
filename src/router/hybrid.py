"""Two-stage 100% local ONNX hybrid retrieval & calibrated cross-encoder reranking.

Stage 1 (Clause-Aware Multi-View Hybrid RRF + MMR, <20 ms at N=30,000):
  - Split compound prompts into 1..3 distinct clauses (`intent.split_clauses`).
  - Run multi-view FTS5 BM25 (pos=3.0, body=1.6, extra=2.0, neg=0.0) as the IDF-precise anchor
    (95.8% frozen / 81.2% stress Hit@1 at N=30k on its own) alongside BGE-small dense search
    (asymmetric query prefix, semantic rescue + 100% Recall@10 + cluster dedup).
  - Fuse across views and clauses with calibrated RRF (k=60) so rare keywords in one clause
    cannot drown out a second clause.
  - Apply MMR diversification with guaranteed per-clause slots -> Top-8 (Top-10 multi-clause).

Stage 2 (Quantized ONNX Cross-Encoder + Negative Subtraction + Calibrated Abstention, <45 ms):
  - Score `(query_or_best_clause, compact_skill_card)` with INT8 ms-marco-MiniLM-L-6-v2.
  - Combine calibrated cross-encoder logit + normalized multi-view BM25 + BGE-small cosine.
  - Explicitly subtract `view_negative` penalties (lexical negative triggers, dense negative
    proximity, disjoint exclusive ecosystem mismatch, pure conceptual Q&A, genericness).
  - Gate selection using calibrated ensemble score AND relative margin / z-score against
    the background candidate distribution so increasing N to 30,000 does not inflate FPR.
  - Select a 2nd skill only if it clears the calibrated gate AND occupies a distinct functional
    cluster (cosine similarity < 0.78) covering a different clause or uncovered prompt terms.
"""
from __future__ import annotations

import math
from typing import Any

from .chunks import best_chunk, detect_ecosystems, ecosystem_mismatch_penalty
from .index import Index
from .intent import IntentSignal, classify_intent, split_clauses
from .local_ir import VectorStore, get_bi_encoder, get_cross_encoder
from .scoring import Query, analyze, correct_spelling, phrase_evidence
from .text import GENERIC
from .workspace import Workspace, matches_any

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

RRF_K = 60.0
PER_VIEW_LIMIT = 60
POOL_SIZE = 8
POOL_SIZE_MULTI = 10
MMR_LAMBDA = 0.78
CLUSTER_DUP_COS = 0.78

# Calibrated Stage-1 RRF weights (measured by aggregate ablation at N=30,000):
# Multi-view FTS5 BM25 provides sharp IDF discrimination across 30k near-duplicate distractors,
# while BGE-small dense rescues vocabulary-mismatch paraphrases into Top-10.
W_BM25_FULL = 3.2
W_BM25_CLAUSE = 1.6
W_DENSE_FULL = 0.65
W_DENSE_CLAUSE = 0.55

# Calibrated Stage-2 ensemble weights & abstention gate.
# ms-marco-MiniLM-L-6-v2 raw logits sit near -11 for irrelevant docs and -5..+9 for true matches.
W_CE = 0.65
W_BM25_SCORE = 5.2        # weight on normalized BM25 lift (bm25 / max_bm25)
W_RRF_SCORE = 2.6         # weight on normalized RRF score
W_DENSE_SCORE = 2.4       # weight on excess BGE-small cosine above 0.50

SCORE_MIN = 0.25          # calibrated ensemble threshold (logit-equivalent scale)
SCORE_SECOND_MIN = 0.70   # stricter floor for 2nd skill
MARGIN_MIN = 3.0          # minimum ensemble lift above background pool mean
DENSE_ABS_MIN = 0.635     # scale-invariant BGE-small cosine gate (p10 POS ≈ 0.64, p90 NEG ≈ 0.64)
CE_FLOOR = -10.5          # hard floor against completely unrelated cross-encoder logits
CE_STRONG_OVERRIDE = -3.5 # sharp CE match can pass without dense_pos >= 0.635 when margin >= 4.0
Z_MIN = 1.4               # minimum CE z-score for weak-dense cases


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-min(x, 30.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(x, -30.0))
    return z / (1.0 + z)


def _format_card(card: dict[str, Any], query_terms: list[str]) -> str:
    """Compact ~75-word skill representation fitting inside max_length=112 tokens."""
    triggers = card.get("triggers_positive") or []
    qset = set(query_terms)
    if len(triggers) > 2 and qset:
        scored_tr = sorted(
            triggers,
            key=lambda t: (-len(qset & set(t.lower().split())), triggers.index(t)),
        )
        chosen_tr = scored_tr[:2]
    else:
        chosen_tr = triggers[:2]
    trig_str = "; ".join(chosen_tr)
    chunks = (card.get("features") or {}).get("view_body") or []
    passage = best_chunk(query_terms, chunks, fallback="")
    parts = [f"{card['name']}: {card['description'][:150]}"]
    if trig_str:
        parts.append(f"Use: {trig_str[:140]}")
    if passage:
        parts.append(f"Ex: {passage[:150]}")
    return "\n".join(parts)


def _mmr_select(ranked_rows: list[int], rrf_scores: dict[int, float], clause_tops: list[list[int]],
                store: VectorStore, pool_size: int = POOL_SIZE, lam: float = MMR_LAMBDA) -> list[int]:
    """Select diverse top candidates while guaranteeing per-clause representation."""
    import numpy as np

    selected: list[int] = []
    seen: set[int] = set()

    # Reserve top 2 candidates from each clause + top 2 overall so multi-skill never loses clause 2.
    if len(clause_tops) > 1:
        for row in ranked_rows[:2]:
            if row not in seen:
                selected.append(row)
                seen.add(row)
        for c_list in clause_tops:
            taken = 0
            for row in c_list:
                if row not in seen:
                    selected.append(row)
                    seen.add(row)
                    taken += 1
                    if taken >= 2 or len(selected) >= pool_size:
                        break
            if len(selected) >= pool_size:
                return selected

    remaining = [r for r in ranked_rows if r not in seen][: max(pool_size * 3, 40)]
    if not remaining:
        return selected

    max_rrf = max(rrf_scores.get(r, 0.0) for r in ranked_rows) or 1.0
    while remaining and len(selected) < pool_size:
        if not selected:
            pick = remaining.pop(0)
            selected.append(pick)
            seen.add(pick)
            continue
        sel_vecs = []
        for s in selected:
            v = store.intent_vector_for_rowid(s)
            if v is not None:
                sel_vecs.append(v)
        sel_mat = np.asarray(sel_vecs, dtype=np.float32) if sel_vecs else None
        best_idx, best_val = 0, -1e9
        for idx, row in enumerate(remaining):
            rel = rrf_scores.get(row, 0.0) / max_rrf
            red = 0.0
            if sel_mat is not None:
                v = store.intent_vector_for_rowid(row)
                if v is not None:
                    red = float(np.max(sel_mat @ v))
            mmr = lam * rel - (1.0 - lam) * max(0.0, red)
            if mmr > best_val:
                best_val = mmr
                best_idx = idx
        pick = remaining.pop(best_idx)
        selected.append(pick)
        seen.add(pick)
    return selected


def _bg_stats(values: list[float]) -> tuple[float, float]:
    """Mean and spread of the candidates behind the leaders: all but the best two of 8 or more, all but the best one of fewer."""
    if not values:
        return -9.5, 1.0
    ordered = sorted(values, reverse=True)
    if len(ordered) >= 8:
        bg = ordered[2:]
    elif len(ordered) >= 4:
        bg = ordered[1:]
    else:
        bg = ordered[1:] or ordered
    mean = sum(bg) / len(bg)
    var = sum((x - mean) ** 2 for x in bg) / max(len(bg), 1)
    std = max(math.sqrt(var), 0.75)
    return mean, std


def _lexical_overlap(query: Query, feat: dict[str, Any]) -> tuple[set[str], float]:
    """Return matched specific terms and normalized lexical trigger overlap in [0, 1]."""
    triggers = feat.get("triggers") or []
    best_p = max((phrase_evidence(query, p) for p in triggers), default=0.0)
    own = {t for p in triggers for t in p}
    vocab = own | set(feat.get("extra") or [])
    matched = {t for t in query.specific if t in vocab}
    return matched, best_p


def _has_skill_overlap(feat_a: dict[str, Any], feat_b: dict[str, Any]) -> float:
    ta = {t for p in feat_a.get("triggers") or [] for t in p if t not in GENERIC}
    tb = {t for p in feat_b.get("triggers") or [] for t in p if t not in GENERIC}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def route_hybrid(
    prompt: str,
    index: Index,
    store: VectorStore,
    workspace: Workspace,
    *,
    intent: IntentSignal | None = None,
    bi_encoder: Any = None,
    cross_encoder: Any = None,
    pool_size: int = POOL_SIZE,
    threshold_offset: float = 0.0,
) -> dict[str, Any]:
    """Run the full 2-stage local ONNX hybrid pipeline on a single prompt."""
    import time

    import numpy as np

    stages: dict[str, float] = {}
    t0 = time.perf_counter()

    intent = intent or classify_intent(prompt)
    if intent.reject_reason:
        return {
            "selected": [],
            "confidence": 0.0,
            "reason": f"pre-filter rejected: {intent.reject_reason}",
            "candidates": [],
            "decided_by": "prefilter",
            "stage_ms": stages,
            "clauses": [],
        }

    query_full = analyze(prompt)
    if not query_full.terms:
        return {
            "selected": [],
            "confidence": 0.0,
            "reason": "the prompt has no content words to match",
            "candidates": [],
            "decided_by": "prefilter",
            "stage_ms": stages,
            "clauses": [],
        }
    correct_spelling(query_full, index)

    clauses = split_clauses(prompt)
    clause_queries: list[Query] = [analyze(c) for c in clauses]
    for cq in clause_queries:
        if cq.terms:
            correct_spelling(cq, index)

    # Full prompt first, then distinct clauses when compound.
    if len(clauses) > 1:
        embed_texts = [BGE_QUERY_PREFIX + prompt, *(BGE_QUERY_PREFIX + c for c in clauses)]
        raw_texts = [prompt, *clauses]
        search_queries = [query_full, *clause_queries]
        bm25_weights = [W_BM25_FULL] + [W_BM25_CLAUSE] * len(clauses)
        dense_weights = [W_DENSE_FULL] + [W_DENSE_CLAUSE] * len(clauses)
    else:
        embed_texts = [BGE_QUERY_PREFIX + prompt]
        raw_texts = [prompt]
        search_queries = [query_full]
        bm25_weights = [W_BM25_FULL]
        dense_weights = [W_DENSE_FULL]

    # --- Stage 1: Hybrid Multi-View BM25 + BGE-small Dense RRF + MMR ---
    emb = bi_encoder or get_bi_encoder()
    q_vecs = emb.encode_queries(embed_texts)
    t_emb = time.perf_counter()
    stages["bi_encode"] = round((t_emb - t0) * 1000, 2)

    dense_lists = store.search_intent_batch(q_vecs, top_k=PER_VIEW_LIMIT)
    t_vec = time.perf_counter()
    stages["vec_search"] = round((t_vec - t_emb) * 1000, 2)

    bm25_lists = [
        index.search(q.terms, limit=PER_VIEW_LIMIT, include_body=True) if q.terms else []
        for q in search_queries
    ]
    t_bm25 = time.perf_counter()
    stages["bm25_search"] = round((t_bm25 - t_vec) * 1000, 2)

    rrf_scores: dict[int, float] = {}
    bm25_best: dict[int, float] = {}
    bm25_full_score: dict[int, float] = {}
    best_dense: dict[int, float] = {}
    best_clause_for: dict[int, tuple[float, int]] = {}  # rowid -> (best_rank_contrib, q_idx)
    clause_tops: list[list[int]] = []

    for q_idx, (bw, dw, d_hits, b_hits) in enumerate(zip(bm25_weights, dense_weights, dense_lists, bm25_lists)):
        local_rrf: dict[int, float] = {}
        for rank_i, (row, score) in enumerate(b_hits):
            contrib = bw / (RRF_K + rank_i + 1)
            rrf_scores[row] = rrf_scores.get(row, 0.0) + contrib
            local_rrf[row] = local_rrf.get(row, 0.0) + contrib
            if q_idx == 0:
                bm25_full_score[row] = score
            if score > bm25_best.get(row, 0.0):
                bm25_best[row] = score
            if q_idx > 0 or len(search_queries) == 1:
                prev = best_clause_for.get(row)
                if prev is None or contrib > prev[0]:
                    best_clause_for[row] = (contrib, q_idx)
        for rank_i, (row, score) in enumerate(d_hits):
            contrib = dw / (RRF_K + rank_i + 1)
            rrf_scores[row] = rrf_scores.get(row, 0.0) + contrib
            local_rrf[row] = local_rrf.get(row, 0.0) + contrib
            if score > best_dense.get(row, -2.0):
                best_dense[row] = score
            if q_idx > 0 and row not in best_clause_for:
                best_clause_for[row] = (contrib, q_idx)
        if q_idx > 0 or len(search_queries) == 1:
            clause_tops.append([r for r, _ in sorted(local_rrf.items(), key=lambda x: -x[1])[:8]])

    if not rrf_scores:
        return {
            "selected": [],
            "confidence": 0.0,
            "reason": "no candidates retrieved",
            "candidates": [],
            "decided_by": "hybrid",
            "stage_ms": stages,
            "clauses": clauses,
        }

    ranked_rows = [r for r, _ in sorted(rrf_scores.items(), key=lambda x: -x[1])]
    eff_pool = max(pool_size, POOL_SIZE_MULTI) if len(clauses) > 1 else pool_size
    pool_rows = _mmr_select(ranked_rows, rrf_scores, clause_tops, store, pool_size=eff_pool)
    cards = index.card_rows(pool_rows)
    pool_rows = [r for r in pool_rows if r in cards]
    t_fuse = time.perf_counter()
    stages["rrf_mmr"] = round((t_fuse - t_bm25) * 1000, 2)

    if not pool_rows:
        return {
            "selected": [],
            "confidence": 0.0,
            "reason": "no usable candidate cards",
            "candidates": [],
            "decided_by": "hybrid",
            "stage_ms": stages,
            "clauses": clauses,
        }

    # Hard pre-filter for pure conceptual Q&A unless a candidate skill explicitly declares Q&A intent.
    if intent.is_conceptual_qa:
        qa_allowed = [r for r in pool_rows if (cards[r].get("features") or {}).get("allow_qa")]
        if not qa_allowed:
            return {
                "selected": [],
                "confidence": 0.0,
                "reason": "pre-filter abstained: pure conceptual Q&A prompt (no Q&A skill matches)",
                "candidates": [{"id": cards[r]["id"], "score": 0.0} for r in pool_rows[:5]],
                "decided_by": "prefilter",
                "stage_ms": stages,
                "clauses": clauses,
            }
        pool_rows = qa_allowed

    # --- Stage 2: Quantized ONNX Cross-Encoder Reranking ---
    pairs: list[tuple[str, str]] = []
    pair_query_vecs: list[Any] = []
    pair_clause_idx: list[int] = []
    for row in pool_rows:
        card = cards[row]
        if len(clauses) > 1:
            _, q_idx = best_clause_for.get(row, (0.0, 0))
            if 0 < q_idx < len(raw_texts):
                q_text = raw_texts[q_idx]
                q_terms = search_queries[q_idx].terms or query_full.terms
                qv = q_vecs[q_idx]
            else:
                q_idx = 0
                q_text = prompt
                q_terms = query_full.terms
                qv = q_vecs[0]
        else:
            q_idx = 0
            q_text = prompt
            q_terms = query_full.terms
            qv = q_vecs[0]
        pairs.append((q_text, _format_card(card, q_terms)))
        pair_query_vecs.append(qv)
        pair_clause_idx.append(q_idx)

    ce = cross_encoder or get_cross_encoder()
    raw_logits = ce.score_pairs(pairs)
    t_ce = time.perf_counter()
    stages["cross_encoder"] = round((t_ce - t_fuse) * 1000, 2)

    # Background statistics for both cross-encoder logits and BM25 pool scores.
    ce_bg_mean, ce_bg_std = _bg_stats(raw_logits)
    bm25_pool_vals = [bm25_best.get(r, 0.0) for r in pool_rows]
    bm25_max = max(bm25_pool_vals) or 1.0
    bm25_full_max = max((bm25_full_score.get(r, 0.0) for r in pool_rows), default=0.0) or bm25_max
    max_rrf = max(rrf_scores.get(r, 0.0) for r in pool_rows) or 1.0
    prompt_ecosystems = set(detect_ecosystems(prompt))

    scored: list[dict[str, Any]] = []
    for row, ce_logit, qv, c_idx in zip(pool_rows, raw_logits, pair_query_vecs, pair_clause_idx):
        card = cards[row]
        feat = card["features"]
        skill_id = card["id"]
        notes: list[str] = []

        q_obj = search_queries[c_idx] if c_idx < len(search_queries) and search_queries[c_idx].terms else query_full
        neg_q = q_obj if len(clauses) > 1 else query_full
        matched_terms, lex_trig = _lexical_overlap(q_obj, feat)
        lex_neg = max((phrase_evidence(neg_q, p, exact=True) for p in feat.get("negatives") or []), default=0.0)

        dense_pos = max(best_dense.get(row, 0.0), store.intent_sim(qv, row))
        dense_neg = store.max_negative_sim(qv, row)
        neg_excess = max(0.0, dense_neg - max(0.74, dense_pos + 0.03))

        skill_ecos = set(feat.get("ecosystems") or [])
        eco_pen = ecosystem_mismatch_penalty(prompt_ecosystems, skill_ecos)

        ws_bonus = 0.0
        signals = feat.get("signals") or []
        if signals and (ce_logit > -5.0 or bm25_best.get(row, 0.0) / bm25_max > 0.7):
            if matches_any(query_full.files, signals):
                ws_bonus = 0.75
                notes.append("file named")
            elif workspace.known and matches_any(workspace.names, [s for s in signals if s not in ("*.md", "*.txt", "*")]):
                ws_bonus = 0.25
                notes.append("workspace match")

        penalty = 0.0
        if lex_neg > 0.42:
            p_lex = 3.2 * lex_neg
            penalty += p_lex
            notes.append(f"neg_lex -{p_lex:.2f}")
        if neg_excess > 0.0:
            p_dense = 5.5 * neg_excess
            penalty += p_dense
            notes.append(f"neg_vec -{p_dense:.2f}")
        if eco_pen > 0.0:
            p_eco = 5.2 * eco_pen
            penalty += p_eco
            notes.append(f"foreign_stack -{p_eco:.2f}")
        if feat.get("generic", 0.0) > 0.50:
            p_gen = 2.6 * (feat["generic"] - 0.42)
            penalty += p_gen
            notes.append(f"generic -{p_gen:.2f}")

        # Ensemble combining calibrated CE lift + normalized multi-view BM25 + RRF + BGE cosine.
        ce_rel = ce_logit - ce_bg_mean
        bm25_norm = 0.65 * (bm25_full_score.get(row, 0.0) / bm25_full_max) + 0.35 * (bm25_best.get(row, 0.0) / bm25_max)
        if len(clauses) > 1 and c_idx > 0:
            bm25_norm = max(bm25_norm, 0.90 * (bm25_best.get(row, 0.0) / bm25_max))
        rrf_norm = rrf_scores.get(row, 0.0) / max_rrf
        dense_lift = max(0.0, dense_pos - 0.50)

        ensemble = (
            W_CE * ce_rel
            + W_BM25_SCORE * bm25_norm
            + W_RRF_SCORE * rrf_norm
            + W_DENSE_SCORE * dense_lift
            + ws_bonus
            - penalty
            - 5.5  # center calibrated score around 0 so >0.35 indicates positive evidence
        )
        z_ce = ce_rel / ce_bg_std
        prob = _sigmoid(ensemble / 2.0)

        scored.append({
            "rowid": row,
            "id": skill_id,
            "adj_logit": ensemble,
            "ce_logit": ce_logit,
            "ce_rel": ce_rel,
            "z_score": z_ce,
            "bm25_norm": bm25_norm,
            "rrf_norm": rrf_norm,
            "dense_pos": dense_pos,
            "score": round(prob, 4),
            "lex_trig": lex_trig,
            "matched": matched_terms,
            "clause_idx": c_idx,
            "generic": feat.get("generic", 0.0),
            "features": feat,
            "notes": notes,
        })

    # Compute margin over the background ensemble scores inside this pool.
    ens_bg_mean, _ = _bg_stats([s["adj_logit"] for s in scored])
    for s in scored:
        s["margin"] = s["adj_logit"] - ens_bg_mean

    scored.sort(key=lambda s: (-s["adj_logit"], s["id"]))
    top = scored[0]
    score_min = SCORE_MIN + threshold_offset
    second_min = SCORE_SECOND_MIN + threshold_offset

    # Stage-2 abstention is DECOUPLED from self-normalized bm25_norm (always 1.0 for #1!).
    # Aggregate ROC analysis across N=30..3,000 shows BGE-small cosine (`dense_pos`) and
    # ensemble margin (`margin_ens`) cleanly separate positives from negatives independent of N:
    #   - POS p25..p50: dense_pos 0.66..0.70, margin_ens 4.0..6.7
    #   - NEG p50..p75: dense_pos 0.57..0.61, margin_ens 2.3..3.2
    def passes_gate(item: dict[str, Any], min_score: float, *, strict_ce: bool = True) -> bool:
        if item["generic"] >= 0.55 and item["adj_logit"] < min_score + 2.5:
            return False
        if item["adj_logit"] < min_score:
            return False
        if item["margin"] < MARGIN_MIN:
            return False
        if item["ce_logit"] < CE_FLOOR:
            return False
        if strict_ce:
            if item["dense_pos"] >= DENSE_ABS_MIN:
                return True
            if item["ce_logit"] >= CE_STRONG_OVERRIDE and item["margin"] >= 4.0 and item["z_score"] >= Z_MIN:
                return True
            return False
        return True

    selected: list[str] = []
    reason = ""
    if passes_gate(top, score_min):
        selected.append(top["id"])
        reason = (
            f"{top['id']} (ens={top['adj_logit']:.2f}, ce={top['ce_logit']:.2f}, "
            f"margin={top['margin']:.2f}, z={top['z_score']:.2f}, bm25={top['bm25_norm']:.2f})"
        )
        if top["notes"]:
            reason += f" [{', '.join(top['notes'])}]"

        v1 = store.intent_vector_for_rowid(top["rowid"])
        for cand in scored[1:8]:
            if cand["generic"] >= 0.55:
                continue
            distinct_clause = len(clauses) > 1 and cand["clause_idx"] != top["clause_idx"] and cand["clause_idx"] > 0
            req_score = (second_min - 0.5) if distinct_clause else (second_min + 0.6)
            if not passes_gate(cand, req_score):
                continue
            v2 = store.intent_vector_for_rowid(cand["rowid"])
            cos_sim = float(np.dot(v1, v2)) if (v1 is not None and v2 is not None) else 0.0
            if cos_sim >= CLUSTER_DUP_COS:
                continue
            if not distinct_clause:
                uncovered = cand["matched"] - top["matched"]
                if len(uncovered) < 2 and cand["adj_logit"] < second_min + 1.5:
                    continue
                if _has_skill_overlap(top["features"], cand["features"]) > 0.55:
                    continue
            selected.append(cand["id"])
            reason += (
                f"; {cand['id']} (clause={cand['clause_idx']}, ens={cand['adj_logit']:.2f}, "
                f"cos12={cos_sim:.2f})"
            )
            break
    else:
        reason = (
            f"abstained: top={top['id']} ens={top['adj_logit']:.2f} (min {score_min:.2f}), "
            f"ce={top['ce_logit']:.2f}, dense={top['dense_pos']:.3f} (min {DENSE_ABS_MIN:.3f}), "
            f"margin={top['margin']:.2f} (min {MARGIN_MIN:.2f}), z={top['z_score']:.2f}"
        )
        if top["notes"]:
            reason += f" [{', '.join(top['notes'])}]"

    stages["decide"] = round((time.perf_counter() - t_ce) * 1000, 2)
    return {
        "selected": selected,
        "confidence": round(top["score"], 3),
        "reason": reason,
        "candidates": [{"id": s["id"], "score": s["score"], "adj_logit": round(s["adj_logit"], 3),
                        "ce_logit": round(s["ce_logit"], 3), "margin": round(s["margin"], 2),
                        "z": round(s["z_score"], 2), "clause": s["clause_idx"]} for s in scored[:10]],
        "decided_by": "local_hybrid",
        "stage_ms": stages,
        "clauses": clauses,
        "bg_mean": round(ens_bg_mean, 3),
        "bg_std": round(ce_bg_std, 3),
    }
