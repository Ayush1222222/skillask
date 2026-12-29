"""100% local, zero-API-key ONNX bi-encoder, cross-encoder, and persistent vector store.

Models (all quantized CPU ONNX, cached locally):
  - Stage 1 Bi-Encoder:    BAAI/bge-small-en-v1.5 (384-dim, via fastembed)
  - Stage 2 Cross-Encoder: Xenova/ms-marco-MiniLM-L-6-v2 (onnx/model_quantized.onnx, via onnxruntime)

Vector index (atomic write-and-rename, float32 memmap for <3ms AVX matmul at N=30,000):
  - view_intent matrix: (N_skills, 384)
  - view_body matrix:   (N_chunks, 384) + int32 chunk->skill index map
  - view_neg matrix:    (N_neg, 384)    + int32 neg->skill index map
All files are written to `.tmp` and committed atomically via `os.replace()` (manifest written last).
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from .chunks import build_intent_view
from .index import Index, _atomic_replace
from .models import Skill

BI_ENCODER_MODEL = "BAAI/bge-small-en-v1.5"
CROSS_ENCODER_REPO = "Xenova/ms-marco-MiniLM-L-6-v2"
CROSS_ENCODER_FILE = "onnx/model_quantized.onnx"
VECTOR_DIM = 384
VEC_VERSION = 1

_lock = threading.Lock()
_bi_encoder: Any = None
_cross_encoder: Any = None
_store_cache: dict[tuple[str, str], "VectorStore"] = {}


def is_available() -> bool:
    """True if local ONNX dependencies (numpy, onnxruntime, fastembed, tokenizers) are importable."""
    try:
        import fastembed  # noqa: F401
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
        return True
    except ImportError:
        return False


def _fastembed_cache_dir() -> str | None:
    """Reuse the default fastembed cache folder if present."""
    import tempfile

    candidate = Path(tempfile.gettempdir()) / "fastembed_cache"
    return str(candidate) if candidate.exists() else None


class LocalBiEncoder:
    """Thread-safe direct ONNX Runtime wrapper around Qdrant/bge-small-en-v1.5-onnx-Q.

    Runs 9x faster than fastembed's default wrapper on warm single queries (~5 ms vs ~45 ms) and
    3.5x faster on bulk builds by capping max_length and reusing a tuned ORT session.
    """

    def __init__(self, model_name: str = BI_ENCODER_MODEL, threads: int = 4, max_length: int = 128):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.model_name = model_name
        self._lock = threading.Lock()
        self._max_length = max_length
        onnx_path, tok_path = self._locate_files()
        tok = Tokenizer.from_file(str(tok_path))
        tok.enable_padding(pad_id=0, pad_token="[PAD]")
        tok.enable_truncation(max_length=max_length)
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(str(onnx_path), sess_options=so, providers=["CPUExecutionProvider"])
        self._input_names = {i.name for i in self._session.get_inputs()}
        self._tokenizer = tok

    def _locate_files(self) -> tuple[Path, Path]:
        cache_dir = _fastembed_cache_dir()
        if cache_dir:
            root = Path(cache_dir) / "models--Qdrant--bge-small-en-v1.5-onnx-Q"
            if root.exists():
                onnx_hits = list(root.rglob("model_optimized.onnx")) or list(root.rglob("*.onnx"))
                tok_hits = list(root.rglob("tokenizer.json"))
                if onnx_hits and tok_hits:
                    return onnx_hits[0], tok_hits[0]
        # Download once via fastembed if not yet cached.
        from fastembed import TextEmbedding

        kwargs: dict[str, Any] = {}
        if cache_dir:
            kwargs["cache_dir"] = cache_dir
        TextEmbedding(self.model_name, **kwargs)
        root = Path(cache_dir or "") / "models--Qdrant--bge-small-en-v1.5-onnx-Q"
        onnx_hits = list(root.rglob("model_optimized.onnx")) or list(root.rglob("*.onnx"))
        tok_hits = list(root.rglob("tokenizer.json"))
        if onnx_hits and tok_hits:
            return onnx_hits[0], tok_hits[0]
        raise RuntimeError("could not locate cached bge-small-en-v1.5 ONNX files")

    def encode(self, texts: list[str], batch_size: int = 64, *, max_chars: int = 600):
        import numpy as np

        if not texts:
            return np.zeros((0, VECTOR_DIM), dtype=np.float32)
        outs = []
        with self._lock:
            for start in range(0, len(texts), batch_size):
                batch = [t[:max_chars] for t in texts[start : start + batch_size]]
                encs = self._tokenizer.encode_batch(batch)
                feed: dict[str, Any] = {
                    "input_ids": np.array([e.ids for e in encs], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in encs], dtype=np.int64),
                }
                if "token_type_ids" in self._input_names:
                    feed["token_type_ids"] = np.array([e.type_ids for e in encs], dtype=np.int64)
                hidden = self._session.run(None, feed)[0]
                # BGE uses CLS token pooling followed by L2 normalization.
                cls_vec = np.asarray(hidden[:, 0, :], dtype=np.float32)
                norms = np.linalg.norm(cls_vec, axis=1, keepdims=True)
                norms[norms == 0] = 1.0
                outs.append(cls_vec / norms)
        return np.vstack(outs)

    def encode_queries(self, queries: list[str]):
        return self.encode([q[:600] for q in queries], batch_size=max(1, len(queries)))


class LocalCrossEncoder:
    """Thread-safe wrapper around quantized INT8 Xenova/ms-marco-MiniLM-L-6-v2."""

    def __init__(self, repo_id: str = CROSS_ENCODER_REPO, filename: str = CROSS_ENCODER_FILE,
                 max_length: int = 112, threads: int = 4):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        try:
            model_path = hf_hub_download(repo_id, filename, local_files_only=True)
            tok_path = hf_hub_download(repo_id, "tokenizer.json", local_files_only=True)
        except Exception:
            model_path = hf_hub_download(repo_id, filename)
            tok_path = hf_hub_download(repo_id, "tokenizer.json")
        tok = Tokenizer.from_file(tok_path)
        tok.enable_padding(pad_id=0, pad_token="[PAD]")
        tok.enable_truncation(max_length=max_length)
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(model_path, sess_options=so, providers=["CPUExecutionProvider"])
        self.input_names = {i.name for i in self.session.get_inputs()}
        self.tokenizer = tok
        self._lock = threading.Lock()

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        import numpy as np

        if not pairs:
            return []
        with self._lock:
            encs = self.tokenizer.encode_batch([(q[:360], d[:520]) for q, d in pairs])
            feed: dict[str, Any] = {
                "input_ids": np.array([e.ids for e in encs], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in encs], dtype=np.int64),
            }
            if "token_type_ids" in self.input_names:
                feed["token_type_ids"] = np.array([e.type_ids for e in encs], dtype=np.int64)
            logits = self.session.run(None, feed)[0].reshape(-1)
        return [float(x) for x in logits]


def get_bi_encoder() -> LocalBiEncoder:
    global _bi_encoder
    if _bi_encoder is None:
        with _lock:
            if _bi_encoder is None:
                _bi_encoder = LocalBiEncoder()
    return _bi_encoder


def get_cross_encoder() -> LocalCrossEncoder:
    global _cross_encoder
    if _cross_encoder is None:
        with _lock:
            if _cross_encoder is None:
                _cross_encoder = LocalCrossEncoder()
    return _cross_encoder


def warm_up_models() -> None:
    """Preload and run one dummy inference on both local ONNX models (for `skillgate serve`)."""
    emb = get_bi_encoder()
    emb.encode_queries(["warmup"])
    ce = get_cross_encoder()
    ce.score_pairs([("warmup query", "warmup document")])


def _registry_key(registry_dir: Path) -> str:
    return hashlib.blake2b(os.path.normcase(os.path.abspath(registry_dir)).encode("utf-8", "replace"), digest_size=8).hexdigest()


def _store_paths(registry_dir: Path, cache_dir: Path, digest: str | None = None) -> dict[str, Path]:
    key = _registry_key(registry_dir)
    dig = f"-{digest[:12]}" if digest else ""
    prefix = f"vec-{key}{dig}-v{VEC_VERSION}"
    return {
        "meta": Path(cache_dir) / f"{prefix}.meta.json",
        "intent": Path(cache_dir) / f"{prefix}.intent.f32",
        "body": Path(cache_dir) / f"{prefix}.body.f32",
        "body_map": Path(cache_dir) / f"{prefix}.body_map.i32",
        "neg": Path(cache_dir) / f"{prefix}.neg.f32",
        "neg_map": Path(cache_dir) / f"{prefix}.neg_map.i32",
        "rowids": Path(cache_dir) / f"{prefix}.rowids.i64",
    }


def _write_array_atomic(path: Path, arr) -> None:
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    try:
        with open(tmp, "wb") as handle:
            arr.tofile(handle)
            handle.flush()
            os.fsync(handle.fileno())
        _atomic_replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        _atomic_replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _encode_dedup(encoder: LocalBiEncoder, texts: list[str], batch_size: int = 64,
                  *, max_chars: int = 600, progress_label: str = "",
                  memo: dict[str, Any] | None = None):
    """Encode unique strings once (optionally reusing `memo`) and reconstruct the full matrix."""
    import numpy as np

    if not texts:
        return np.zeros((0, VECTOR_DIM), dtype=np.float32)
    unique_texts: list[str] = []
    text_to_idx: dict[str, int] = {}
    mapping: list[int] = []
    for t in texts:
        key = t[:max_chars]
        idx = text_to_idx.get(key)
        if idx is None:
            idx = len(unique_texts)
            text_to_idx[key] = idx
            unique_texts.append(key)
        mapping.append(idx)

    # Pull any already-encoded vectors from `memo`, encode only misses.
    miss_indices: list[int] = []
    miss_texts: list[str] = []
    if memo is not None:
        for i, key in enumerate(unique_texts):
            if key not in memo:
                miss_indices.append(i)
                miss_texts.append(key)
    else:
        miss_indices = list(range(len(unique_texts)))
        miss_texts = unique_texts

    t0 = time.perf_counter()
    if miss_texts:
        if progress_label and len(miss_texts) >= 1000:
            chunks = []
            step = max(batch_size * 16, 1024)
            for i in range(0, len(miss_texts), step):
                part = miss_texts[i : i + step]
                chunks.append(encoder.encode(part, batch_size=batch_size, max_chars=max_chars))
                done = min(i + step, len(miss_texts))
                dt = time.perf_counter() - t0
                print(f"[vec] {progress_label}: {done}/{len(miss_texts)} ({done/max(dt,0.01):.1f}/s, {dt:.0f}s elapsed)", flush=True)
            miss_vecs = np.vstack(chunks)
        else:
            miss_vecs = encoder.encode(miss_texts, batch_size=batch_size, max_chars=max_chars)
        if memo is not None:
            for key, vec in zip(miss_texts, miss_vecs):
                memo[key] = vec
    else:
        miss_vecs = None

    if memo is not None:
        uniq_vecs = np.vstack([memo[k] for k in unique_texts])
    else:
        uniq_vecs = miss_vecs
    if len(unique_texts) == len(texts):
        return uniq_vecs
    return uniq_vecs[np.asarray(mapping, dtype=np.int64)]


class VectorStore:
    """Read-only memory-mapped multi-view vector index (intent, body chunks, negative triggers)."""

    def __init__(self, digest: str, model: str, rowids, intent_mat, body_mat, body_map, neg_mat, neg_map):
        import numpy as np

        self.digest = digest
        self.model = model
        self.rowids = rowids  # int64 array of sqlite rowids, length = N_skills
        self.intent = intent_mat  # float32 (N_skills, dim)
        self.body = body_mat      # float32 (N_body, dim)
        self.body_map = body_map  # int32 (N_body,) -> skill index in 0..N_skills-1
        self.neg = neg_mat        # float32 (N_neg, dim)
        self.neg_map = neg_map    # int32 (N_neg,) -> skill index in 0..N_skills-1
        self.rowid_to_idx = {int(r): i for i, r in enumerate(rowids.tolist())}
        # Precompute skill->neg row indices lazily for O(1) negative checks on Top-K candidates.
        self._neg_by_skill: dict[int, list[int]] | None = None
        self.dim = int(intent_mat.shape[1]) if intent_mat.ndim == 2 else VECTOR_DIM
        self.count = int(intent_mat.shape[0])
        self._np = np

    def neg_indices_for(self, skill_idx: int) -> list[int]:
        if self._neg_by_skill is None:
            grouped: dict[int, list[int]] = {}
            for neg_i, s_i in enumerate(self.neg_map.tolist()):
                grouped.setdefault(int(s_i), []).append(neg_i)
            self._neg_by_skill = grouped
        return self._neg_by_skill.get(skill_idx, [])

    def search_intent_batch(self, query_vecs, top_k: int = 60) -> list[list[tuple[int, float]]]:
        """Fast exact normalized dot-product search over view_intent only (~2 ms at N=30,000)."""
        np = self._np
        if self.count == 0 or query_vecs.shape[0] == 0:
            return [[] for _ in range(query_vecs.shape[0])]
        scores = self.intent @ query_vecs.T
        results: list[list[tuple[int, float]]] = []
        k = min(top_k, self.count)
        for ci in range(scores.shape[1]):
            col = scores[:, ci]
            if k < self.count:
                part = np.argpartition(col, -k)[-k:]
                order = part[np.argsort(-col[part])]
            else:
                order = np.argsort(-col)
            results.append([(int(self.rowids[i]), float(col[i])) for i in order])
        return results

    def search_batch(self, query_vecs, top_k: int = 60) -> list[list[tuple[int, float]]]:
        """Exact normalized dot-product search over BOTH view_intent and view_body (max-pooled).

        Returns one sorted list of `(sqlite_rowid, max_cosine)` per query vector.
        """
        np = self._np
        if self.count == 0 or query_vecs.shape[0] == 0:
            return [[] for _ in range(query_vecs.shape[0])]
        # Single BLAS GEMM across all clauses: (N_skills, C)
        s_intent = self.intent @ query_vecs.T
        if self.body.shape[0] > 0:
            s_body = self.body @ query_vecs.T
            # Combine intent and max body chunk per skill.
            best_body = np.full_like(s_intent, -2.0)
            np.maximum.at(best_body, self.body_map, s_body)
            # Weighted fusion favoring exact intent match while rescuing full-body matches.
            scores = np.maximum(s_intent, 0.96 * best_body)
        else:
            scores = s_intent

        results: list[list[tuple[int, float]]] = []
        k = min(top_k, self.count)
        for ci in range(scores.shape[1]):
            col = scores[:, ci]
            if k < self.count:
                part = np.argpartition(col, -k)[-k:]
                order = part[np.argsort(-col[part])]
            else:
                order = np.argsort(-col)
            results.append([(int(self.rowids[i]), float(col[i])) for i in order])
        return results

    def intent_vector_for_rowid(self, rowid: int):
        idx = self.rowid_to_idx.get(rowid)
        return self.intent[idx] if idx is not None else None

    def max_negative_sim(self, query_vec, rowid: int) -> float:
        """Maximum cosine similarity between the query and any negative trigger of `rowid`."""
        idx = self.rowid_to_idx.get(rowid)
        if idx is None or self.neg.shape[0] == 0:
            return 0.0
        nidxs = self.neg_indices_for(idx)
        if not nidxs:
            return 0.0
        sims = self.neg[nidxs] @ query_vec
        return float(self._np.max(sims))

    def intent_sim(self, query_vec, rowid: int) -> float:
        idx = self.rowid_to_idx.get(rowid)
        if idx is None:
            return 0.0
        return float(self.intent[idx] @ query_vec)


def load_vector_store(registry_dir: Path, cache_dir: Path, expected_digest: str | None) -> VectorStore | None:
    """Load the persisted memmapped vector store if present, complete, and matching `expected_digest`."""
    if not expected_digest:
        return None
    cache_key = (os.path.normcase(os.path.abspath(registry_dir)), expected_digest)
    cached = _store_cache.get(cache_key)
    if cached is not None:
        return cached
    paths = _store_paths(registry_dir, cache_dir, expected_digest)
    if not paths["meta"].exists():
        return None
    try:
        import numpy as np

        meta = json.loads(paths["meta"].read_text(encoding="utf-8"))
        if (meta.get("version") != VEC_VERSION
                or meta.get("digest") != expected_digest
                or meta.get("model") != BI_ENCODER_MODEL):
            return None
        dim = int(meta["dim"])
        n_skills = int(meta["skill_count"])
        n_body = int(meta["body_count"])
        n_neg = int(meta["neg_count"])

        # Verify exact byte sizes so a truncated or torn file can never be loaded.
        checks = [
            (paths["rowids"], n_skills * 8),
            (paths["intent"], n_skills * dim * 4),
            (paths["body"], n_body * dim * 4),
            (paths["body_map"], n_body * 4),
            (paths["neg"], n_neg * dim * 4),
            (paths["neg_map"], n_neg * 4),
        ]
        for p, expected_bytes in checks:
            if not p.exists() or p.stat().st_size != expected_bytes:
                return None

        rowids = np.fromfile(paths["rowids"], dtype=np.int64)
        intent = np.memmap(paths["intent"], dtype=np.float32, mode="r", shape=(n_skills, dim)) if n_skills else np.zeros((0, dim), dtype=np.float32)
        body = np.memmap(paths["body"], dtype=np.float32, mode="r", shape=(n_body, dim)) if n_body else np.zeros((0, dim), dtype=np.float32)
        body_map = np.fromfile(paths["body_map"], dtype=np.int32) if n_body else np.zeros((0,), dtype=np.int32)
        neg = np.memmap(paths["neg"], dtype=np.float32, mode="r", shape=(n_neg, dim)) if n_neg else np.zeros((0, dim), dtype=np.float32)
        neg_map = np.fromfile(paths["neg_map"], dtype=np.int32) if n_neg else np.zeros((0,), dtype=np.int32)
        store = VectorStore(expected_digest, BI_ENCODER_MODEL, rowids, intent, body, body_map, neg, neg_map)
        _store_cache[cache_key] = store
        return store
    except (OSError, ValueError, KeyError, TypeError):
        return None


def clear_store_cache() -> None:
    _store_cache.clear()


def build_vector_store(index: Index, registry_dir: Path, cache_dir: Path,
                       *, encoder: LocalBiEncoder | None = None,
                       max_body_chunks_per_skill: int = 2,
                       progress: bool = False,
                       memo: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build and atomically persist the multi-view vector index for a complete SQLite `index`."""
    import numpy as np

    digest = index.digest()
    if not index.complete or not digest:
        raise RuntimeError("cannot build vector store for an incomplete SQLite index")

    os.makedirs(cache_dir, exist_ok=True)
    paths = _store_paths(registry_dir, cache_dir, digest)
    existing = load_vector_store(registry_dir, cache_dir, digest)
    if existing is not None:
        return {"reused": True, "skills": existing.count, "body_chunks": int(existing.body.shape[0]), "neg_chunks": int(existing.neg.shape[0])}

    enc = encoder or get_bi_encoder()
    # Reuse the single 4-thread P-core encoder to avoid extra spinning ORT pools.
    t0 = time.perf_counter()

    rowids_list: list[int] = []
    intent_texts: list[str] = []
    body_texts: list[str] = []
    body_map_list: list[int] = []
    neg_texts: list[str] = []
    neg_map_list: list[int] = []

    cursor = index.db.execute("SELECT rowid, file, features, payload FROM skills WHERE ok=1 ORDER BY rowid")
    for rowid, file, feat_raw, payload_raw in cursor:
        skill_idx = len(rowids_list)
        rowids_list.append(int(rowid))
        p = json.loads(payload_raw)
        f = json.loads(feat_raw)
        skill_obj = Skill(
            id=file[:-3],
            name=p["name"],
            description=p["description"],
            triggers_positive=p["triggers_positive"],
            triggers_negative=p["triggers_negative"],
            file_signals=p["file_signals"],
            body="",
        )
        intent_texts.append(build_intent_view(skill_obj))
        chunks = f.get("view_body") or []
        for ch in chunks[:max_body_chunks_per_skill]:
            if ch:
                body_texts.append(f"{p['name']}. {ch[:750]}")
                body_map_list.append(skill_idx)
        for neg in f.get("view_negative") or []:
            if neg:
                neg_texts.append(neg)
                neg_map_list.append(skill_idx)

    if progress:
        print(f"[vec] collected {len(rowids_list)} skills, {len(body_texts)} body chunks, {len(neg_texts)} negs in {time.perf_counter()-t0:.1f}s", flush=True)

    t1 = time.perf_counter()
    intent_mat = _encode_dedup(enc, intent_texts, batch_size=64, max_chars=480,
                               progress_label="intent" if progress else "", memo=memo)
    if progress:
        print(f"[vec] intent encoded ({intent_mat.shape}) in {time.perf_counter()-t1:.1f}s", flush=True)

    t2 = time.perf_counter()
    body_mat = _encode_dedup(enc, body_texts, batch_size=64, max_chars=400,
                             progress_label="body" if progress else "", memo=memo)
    if progress:
        print(f"[vec] body encoded ({body_mat.shape}) in {time.perf_counter()-t2:.1f}s", flush=True)

    t3 = time.perf_counter()
    neg_mat = _encode_dedup(enc, neg_texts, batch_size=64, max_chars=240,
                            progress_label="neg" if progress else "", memo=memo)
    if progress:
        print(f"[vec] neg encoded ({neg_mat.shape}) in {time.perf_counter()-t3:.1f}s", flush=True)

    rowids_arr = np.asarray(rowids_list, dtype=np.int64)
    body_map_arr = np.asarray(body_map_list, dtype=np.int32)
    neg_map_arr = np.asarray(neg_map_list, dtype=np.int32)

    # Atomic write: data files first, manifest JSON LAST (commit point).
    _write_array_atomic(paths["rowids"], rowids_arr)
    _write_array_atomic(paths["intent"], intent_mat)
    _write_array_atomic(paths["body"], body_mat)
    _write_array_atomic(paths["body_map"], body_map_arr)
    _write_array_atomic(paths["neg"], neg_mat)
    _write_array_atomic(paths["neg_map"], neg_map_arr)

    meta = {
        "version": VEC_VERSION,
        "digest": digest,
        "model": BI_ENCODER_MODEL,
        "dim": int(intent_mat.shape[1]) if intent_mat.ndim == 2 else VECTOR_DIM,
        "skill_count": int(intent_mat.shape[0]),
        "body_count": int(body_mat.shape[0]),
        "neg_count": int(neg_mat.shape[0]),
    }
    _write_json_atomic(paths["meta"], meta)
    _store_cache.pop((os.path.normcase(os.path.abspath(registry_dir)), digest), None)
    return {
        "reused": False,
        "skills": meta["skill_count"],
        "body_chunks": meta["body_count"],
        "neg_chunks": meta["neg_count"],
        "seconds": round(time.perf_counter() - t0, 2),
    }
