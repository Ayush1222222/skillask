"""Optional semantic similarity for stage 2. Off by default; any failure falls back to local scoring.

Skill vectors are cached in the index by content hash. A registry of up to SMALL skills is compared
in full, which can find a skill that shares no words with the prompt. In a larger one, vectors only
re-score the lexical candidates.

Skill vectors are only computed by `python -m router.engine --build`. A route embeds just the prompt:
embedding the registry does not fit in a prompt's time budget, and retrying it on every prompt would
burn quota. A skill edited since the last build is scored without a vector.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
from array import array

from .config import RouterConfig
from .index import Index
from .net import NetError, post_json, run_with_deadline

SMALL = 2000
BATCH = 100
# model, and the cosine range that means "unrelated" to "clearly the same topic". Ranges differ by
# model and are rough estimates, so similarity only adds to a score and never decides alone.
MODELS = {
    "openai": ("text-embedding-3-small", 0.25, 0.60),
    "gemini": ("gemini-embedding-001", 0.62, 0.80),
    "sentence-transformers": ("sentence-transformers/all-MiniLM-L6-v2", 0.20, 0.60),
}
_local_model = None


def _embed(config: RouterConfig, texts: list[str], is_query: bool, seconds: float) -> list[list[float]]:
    model = MODELS[config.embeddings][0]
    if config.embeddings == "openai":
        if "OPENAI_API_KEY" not in config.keys:
            raise NetError("OPENAI_API_KEY is not set")
        data = post_json("https://api.openai.com/v1/embeddings", {"model": model, "input": texts, "dimensions": 512},
                         {"authorization": f"Bearer {config.keys['OPENAI_API_KEY']}"}, seconds)
        return [item["embedding"] for item in sorted(data["data"], key=lambda item: item["index"])]
    if config.embeddings == "gemini":
        if "GEMINI_API_KEY" not in config.keys:
            raise NetError("GEMINI_API_KEY is not set")
        kind = "RETRIEVAL_QUERY" if is_query else "RETRIEVAL_DOCUMENT"
        requests = [{"model": f"models/{model}", "content": {"parts": [{"text": t}]}, "taskType": kind, "outputDimensionality": 768}
                    for t in texts]
        data = post_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents",
                         {"requests": requests}, {"x-goog-api-key": config.keys["GEMINI_API_KEY"]}, seconds)
        return [item["values"] for item in data["embeddings"]]

    def local() -> list[list[float]]:
        global _local_model
        if _local_model is None:
            from sentence_transformers import SentenceTransformer

            _local_model = SentenceTransformer(model)
        return [[float(x) for x in v] for v in _local_model.encode(texts)]

    return run_with_deadline(local, seconds)


def _pack(vector: list[float]) -> bytes:
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return array("f", [x / norm for x in vector]).tobytes()


def _dot(a: array, b: array) -> float:
    return sum(x * y for x, y in zip(a, b)) if len(a) == len(b) else 0.0


def _texts(index: Index, rows: list[int]) -> dict[int, str]:
    out = {}
    for start in range(0, len(rows), 500):
        part = rows[start : start + 500]
        marks = ",".join("?" * len(part))
        for row, payload in index.db.execute(f"SELECT rowid, payload FROM skills WHERE ok=1 AND rowid IN ({marks})", part):
            data = json.loads(payload)
            out[row] = f"{data['name']}. {data['description']} {'; '.join(data['triggers_positive'])}"[:2000]
    return out


def ensure_vectors(index: Index, rows: list[int], config: RouterConfig, deadline: float, fetch: bool = True) -> dict[int, array]:
    """Cached vectors by rowid; with `fetch`, missing ones are requested and stored first."""
    model = MODELS[config.embeddings][0]
    texts = _texts(index, rows)
    keys = {row: hashlib.blake2b(f"{model}\0{text}".encode("utf-8", "replace"), digest_size=16).hexdigest() for row, text in texts.items()}
    found: dict[str, bytes] = {}
    wanted = list(keys.values())
    for start in range(0, len(wanted), 500):
        part = wanted[start : start + 500]
        marks = ",".join("?" * len(part))
        found.update(index.db.execute(f"SELECT key, vector FROM vectors WHERE key IN ({marks})", part).fetchall())
    missing = [row for row in keys if keys[row] not in found] if fetch else []
    for start in range(0, len(missing), BATCH):
        part = missing[start : start + BATCH]
        vectors = [_pack(v) for v in _embed(config, [texts[r] for r in part], False, deadline - time.monotonic())]
        if len(vectors) != len(part):
            raise NetError("unexpected response shape")
        fresh = [(keys[row], vector) for row, vector in zip(part, vectors)]
        found.update(fresh)
        try:
            index.db.executemany("INSERT OR REPLACE INTO vectors VALUES(?,?)", fresh)
        except sqlite3.Error:
            pass  # a cache write is optional
    return {row: array("f", found[key]) for row, key in keys.items() if key in found}


def similarities(index: Index, text: str, lexical_rows: list[int], config: RouterConfig, deadline: float) -> dict[int, float]:
    """rowid -> 0..1 semantic evidence. Raises NetError on any failure."""
    _, low, high = MODELS[config.embeddings]
    rows = index.rowids() if index.count() <= SMALL else lexical_rows
    if not rows:
        return {}
    try:
        vectors = ensure_vectors(index, rows, config, deadline, fetch=False)
        if not vectors:
            raise NetError("no skill vectors yet; run `python -m router.engine --build`")
        query = array("f", _pack(_embed(config, [text[:2000]], True, deadline - time.monotonic())[0]))
    except (KeyError, IndexError, TypeError, ValueError, sqlite3.Error):
        raise NetError("unexpected response shape") from None
    scores = {row: min(1.0, (_dot(query, vector) - low) / (high - low)) for row, vector in vectors.items()}
    best = sorted((item for item in scores.items() if item[1] > 0), key=lambda item: -item[1])
    return dict(best[:30])
