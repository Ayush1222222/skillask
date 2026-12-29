"""Persisted multi-view skill index: one SQLite file per registry, built atomically.

Schema v2 indexes three distinct views per skill:
  - pos:   positive triggers + concepts (view_intent lexical)
  - body:  chunked full SKILL.md body text (view_body lexical)
  - extra: name, id, description + concepts
  - neg:   negative trigger terms (never boosts positive BM25; used for penalty lookup)

Cold builds write into a temporary SQLite file and atomically swap it into place with
`os.replace()` once complete, so concurrent readers can never observe a partial or half-built
index. Incremental updates run in short transactions under WAL. If the cache cannot be used, the
index falls back to memory.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from collections.abc import Iterable
from pathlib import Path

from .chunks import build_views, negative_terms
from .models import Skill, estimate_tokens
from .registry import SkillFormatError, parse_skill, read_bytes, scan_registry
from .sanitizer import SANITIZER_VERSION
from .text import GENERIC, TEXT_VERSION, concepts_of, tokenize

SCHEMA_VERSION = 2
BATCH = 500
LARGE = 5000  # from this many skills on, a prompt checks the folder timestamp, not every file
MATCH_BUDGET = 20_000  # most postings one query may touch; keeps 100k-skill queries fast
CONCEPT_PREFIX = "zzc"
_BUSY_MS = 400

_TABLES = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS skills(
  rowid INTEGER PRIMARY KEY, file TEXT UNIQUE NOT NULL, mtime INTEGER, size INTEGER,
  ok INTEGER, tokens INTEGER, features TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS df(term TEXT PRIMARY KEY, n INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS vectors(key TEXT PRIMARY KEY, vector BLOB) WITHOUT ROWID;
"""
_FTS = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5("
    "pos, body, extra, neg, tokenize='unicode61 remove_diacritics 0')"
)
_NO_FTS = """
CREATE TABLE IF NOT EXISTS postings(term TEXT, doc INTEGER, tf REAL, PRIMARY KEY(term, doc)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS postings_doc ON postings(doc);
"""


def _unique(terms: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(terms))


def features(skill: Skill) -> dict:
    """Everything scoring and multi-view retrieval need, precomputed."""
    triggers = [_unique(tokenize(t)) for t in skill.triggers_positive]
    triggers = [t for t in triggers if t]
    own = {term for trigger in triggers for term in trigger}
    extra = [
        t for t in _unique(tokenize(f"{skill.name} {skill.id.replace('-', ' ')} {skill.description}"))
        if t not in own
    ]
    negatives = []
    for text in skill.triggers_negative:
        terms = [t for t in negative_terms(text) if t not in own]
        if any(t not in GENERIC for t in terms):
            negatives.append(terms)
    # A skill is generic when its triggers rarely name anything specific. Computed from the
    # wording alone: the registry's `kind` label is deliberately never consulted.
    vague = sum(1 for t in triggers if sum(1 for term in t if term not in GENERIC) <= 1)
    tokens = [term for t in triggers for term in t]
    share = sum(1 for t in tokens if t in GENERIC) / len(tokens) if tokens else 1.0
    generic = 0.6 * (vague / len(triggers) if triggers else 1.0) + 0.4 * min(1.0, share * 1.5)
    views = build_views(skill)
    return {
        "triggers": triggers,
        "extra": extra,
        "negatives": negatives,
        "generic": round(generic, 3),
        "signals": skill.file_signals,
        "view_body": views["view_body"],
        "view_negative": views["view_negative"],
        "ecosystems": views["ecosystems"],
        "allow_qa": views["allow_qa"],
    }


def _with_concepts(terms: Iterable[str]) -> str:
    out = []
    for term in terms:
        out.append(term)
        out.extend(CONCEPT_PREFIX + name for name in concepts_of(term))
    return " ".join(out)


def _body_tokens(chunks: list[str], limit: int = 1200) -> list[str]:
    """Tokenized full-body view for FTS5 BM25 (capped per skill to bound index bloat)."""
    if not chunks:
        return []
    out = tokenize(" ".join(chunks))
    return out[:limit]


def _payload(skill: Skill) -> str:
    return json.dumps({
        "id": skill.id, "name": skill.name, "description": skill.description, "kind": skill.kind,
        "triggers_positive": skill.triggers_positive, "triggers_negative": skill.triggers_negative,
        "file_signals": skill.file_signals, "verification_rules": skill.verification_rules,
        "body": skill.body, "removed": skill.removed,
    }, default=str)


def _atomic_replace(src: Path, dst: Path) -> None:
    """Replace `dst` with `src`, retrying briefly for Windows file handles."""
    for attempt in range(8):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.05 * (2 ** min(attempt, 4)))


def _cleanup_sidecars(path: Path) -> None:
    for suffix in ("-wal", "-shm", ""):
        target = Path(str(path) + suffix)
        try:
            if target.exists():
                target.unlink()
        except OSError:
            pass


def _checkpoint_and_close(db: sqlite3.Connection) -> None:
    try:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.Error:
        pass
    try:
        db.close()
    except sqlite3.Error:
        pass


class Index:
    """Open with `Index.open(registry_dir, cache_dir, deadline)`."""

    def __init__(self, registry_dir: Path, connection: sqlite3.Connection, persisted: bool,
                 path: Path | None = None):
        self.registry_dir = registry_dir
        self.db = connection
        self.persisted = persisted
        self.path = path
        self.complete = False
        self._fts: bool | None = None

    # -- opening -----------------------------------------------------------------------------
    @classmethod
    def open(cls, registry_dir: Path, cache_dir: Path | None, deadline: float,
             full_scan: bool = False) -> "Index":
        registry_dir = Path(os.path.abspath(registry_dir))
        try:
            folder_time = str(os.stat(registry_dir).st_mtime_ns)
        except OSError:
            folder_time = ""
        files = None
        if cache_dir is not None:
            path = cache_file(registry_dir, cache_dir)
            # Cold build: construct into a temp SQLite file and atomically rename ONLY if complete.
            if not path.exists():
                try:
                    os.makedirs(cache_dir, exist_ok=True)
                    files = scan_registry(registry_dir)
                    built = cls._build_atomic(registry_dir, path, files, deadline, folder_time)
                    if built is not None:
                        return built
                    # Cold build did not finish in time (or failed): do NOT publish a partial DB.
                    # Fall back to an in-memory incomplete index so callers see `complete=False`.
                    mem = cls(registry_dir, _connect(":memory:"), False)
                    mem._prepare()
                    return mem
                except OSError:
                    pass  # unusable cache_dir: fall through to :memory: rebuild below

            for attempt in range(2):
                index = None
                try:
                    os.makedirs(cache_dir, exist_ok=True)
                    index = cls(registry_dir, _connect(str(path)), True, path=path)
                    index._prepare()
                    if not full_scan and index._unchanged_large(folder_time):
                        return index
                    files = scan_registry(registry_dir) if files is None else files
                    if full_scan and index._get("digest") is None:
                        index.close()
                        built = cls._build_atomic(registry_dir, path, files, deadline, folder_time)
                        if built is not None:
                            return built
                        break
                    index.update(files, deadline)
                    if index.complete and index._get("folder_time") != folder_time:
                        index._set("folder_time", folder_time)
                    return index
                except sqlite3.OperationalError as error:
                    if index is not None:
                        if "locked" in str(error) or "busy" in str(error):
                            try:
                                if index.count():
                                    return index
                            except sqlite3.Error:
                                pass
                        index.close()
                    break
                except (sqlite3.DatabaseError, ValueError):
                    if index is not None:
                        index.close()
                    if attempt or not _discard(path):
                        break
                    # Rebuild cleanly from scratch via atomic temp build.
                    files = scan_registry(registry_dir) if files is None else files
                    built = cls._build_atomic(registry_dir, path, files, deadline, folder_time)
                    if built is not None:
                        return built
                except OSError:
                    break
        index = cls(registry_dir, _connect(":memory:"), False)
        index._prepare()
        index.update(scan_registry(registry_dir) if files is None else files, deadline)
        return index

    @classmethod
    def _build_atomic(cls, registry_dir: Path, target: Path, files: dict[str, tuple[int, int]],
                      deadline: float, folder_time: str) -> "Index | None":
        """Build a brand-new SQLite index in a temp file and atomically swap into `target`.

        Returns the opened Index on complete success, or None if deadline expired or build failed.
        Never leaves a partial file at `target`.
        """
        if time.monotonic() > deadline:
            return None
        tmp = target.with_name(f"{target.name}.tmp.{os.getpid()}.{threading.get_ident()}")
        _cleanup_sidecars(tmp)
        temp_idx = None
        try:
            db = _connect(str(tmp), wal=False)
            db.execute("PRAGMA synchronous=OFF")
            temp_idx = cls(registry_dir, db, True, path=tmp)
            temp_idx._prepare()
            temp_idx.update(files, deadline)
            if not temp_idx.complete:
                temp_idx.close()
                temp_idx = None
                _cleanup_sidecars(tmp)
                return None
            if folder_time:
                temp_idx._set("folder_time", folder_time)
            temp_idx.db.execute("PRAGMA journal_mode=WAL")
            temp_idx.db.execute("PRAGMA synchronous=NORMAL")
            _checkpoint_and_close(temp_idx.db)
            temp_idx = None
            _cleanup_sidecars(Path(str(tmp))) if False else None
            for suffix in ("-wal", "-shm"):
                side = Path(str(tmp) + suffix)
                if side.exists():
                    try:
                        side.unlink()
                    except OSError:
                        pass
            # Drop stale WAL/SHM belonging to an older/corrupt target before swap.
            for suffix in ("-wal", "-shm"):
                old_side = Path(str(target) + suffix)
                if old_side.exists():
                    try:
                        old_side.unlink()
                    except OSError:
                        pass
            _atomic_replace(tmp, target)
            opened = cls(registry_dir, _connect(str(target)), True, path=target)
            opened._prepare()
            opened.complete = True
            return opened
        except (sqlite3.Error, OSError, ValueError):
            if temp_idx is not None:
                temp_idx.close()
            _cleanup_sidecars(tmp)
            return None

    def _unchanged_large(self, folder_time: str) -> bool:
        """Listing 100,000 files on every prompt costs more than routing does."""
        if (self._get("digest") is None or int(self._get("count") or 0) < LARGE
                or self._get("folder_time") != folder_time):
            return False
        self.complete = True
        return True

    def close(self) -> None:
        try:
            self.db.close()
        except sqlite3.Error:
            pass

    def _prepare(self) -> None:
        if self._get("schema") == str(SCHEMA_VERSION):
            self._fts = self._get("fts") == "1"
            return
        self.db.executescript(_TABLES)
        try:
            self.db.execute(_FTS)
            self._fts = True
        except sqlite3.OperationalError as error:
            if "fts5" not in str(error):
                raise
            self.db.executescript(_NO_FTS)
            self._fts = False
        self._set("fts", "1" if self._fts else "0")
        self._set("schema", str(SCHEMA_VERSION))

    def _get(self, key: str) -> str | None:
        try:
            row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        except sqlite3.OperationalError as error:
            if "no such table" in str(error):
                return None
            raise
        return row[0] if row else None

    def digest(self) -> str | None:
        return self._get("digest")

    def _set(self, key: str, value: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, value))

    # -- updating ----------------------------------------------------------------------------
    def update(self, files: dict[str, tuple[int, int]], deadline: float) -> None:
        """Bring the index in line with the registry, stopping at `deadline` with progress kept."""
        joined = "\n".join(f"{name}|{mtime}|{size}" for name, (mtime, size) in sorted(files.items()))
        digest = hashlib.blake2b(joined.encode("utf-8", "replace"), digest_size=16).hexdigest()
        if self._get("digest") == digest:
            self.complete = True
            return
        known = {name: (mtime, size) for name, mtime, size in self.db.execute("SELECT file, mtime, size FROM skills")}
        gone = [name for name in known if name not in files]
        changed = [name for name, stamp in files.items() if known.get(name) != stamp]
        for start in range(0, len(changed) + 1, BATCH):
            batch = changed[start : start + BATCH]
            parsed = []
            for name, data in _read_ahead(self.registry_dir, batch, deadline):
                if time.monotonic() > deadline:
                    break
                try:
                    parsed.append((name, parse_skill(self.registry_dir / name, data)))
                except (SkillFormatError, OSError):
                    parsed.append((name, None))
            self.db.execute("BEGIN IMMEDIATE")
            try:
                self._delete(gone if start == 0 else [])
                self._delete([name for name, _ in parsed])
                self._insert(parsed, files)
                finished = start + BATCH > len(changed) and len(parsed) == len(batch)
                if finished:
                    self._finish(digest)
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            if finished:
                self.complete = True
                return
            if len(parsed) < len(batch) or time.monotonic() > deadline:
                return

    def _delete(self, names: list[str]) -> None:
        for name in names:
            row = self.db.execute("SELECT rowid FROM skills WHERE file=?", (name,)).fetchone()
            if row:
                self.db.execute("DELETE FROM skills WHERE rowid=?", row)
                self.db.execute("DELETE FROM fts WHERE rowid=?" if self._fts else "DELETE FROM postings WHERE doc=?", row)

    def _insert(self, parsed: list[tuple[str, Skill | None]], files: dict[str, tuple[int, int]]) -> None:
        for name, skill in parsed:
            mtime, size = files[name]
            if skill is None:
                self.db.execute("INSERT INTO skills(file,mtime,size,ok,tokens) VALUES(?,?,?,0,0)", (name, mtime, size))
                continue
            data = features(skill)
            row = self.db.execute(
                "INSERT INTO skills(file,mtime,size,ok,tokens,features,payload) VALUES(?,?,?,1,?,?,?)",
                (name, mtime, size, estimate_tokens(skill.body), json.dumps(data), _payload(skill)),
            ).lastrowid
            pos = _with_concepts(term for trigger in data["triggers"] for term in trigger)
            body_text = " ".join(_body_tokens(data["view_body"]))
            extra = _with_concepts(data["extra"])
            neg = " ".join(term for group in data["negatives"] for term in group)
            if self._fts:
                self.db.execute(
                    "INSERT INTO fts(rowid,pos,body,extra,neg) VALUES(?,?,?,?,?)",
                    (row, pos, body_text, extra, neg),
                )
            else:
                counts: dict[str, float] = {}
                for text, value in ((pos, 3.0), (body_text, 1.2), (extra, 1.5)):
                    for term in text.split():
                        counts[term] = counts.get(term, 0.0) + value
                self.db.executemany("INSERT INTO postings VALUES(?,?,?)", [(t, row, n) for t, n in counts.items()])

    def _finish(self, digest: str) -> None:
        self.db.execute("DELETE FROM df")
        if self._fts:
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.vocab USING fts5vocab(main, fts, row)")
            self.db.execute("INSERT INTO df SELECT term, doc FROM temp.vocab")
        else:
            self.db.execute("INSERT INTO df SELECT term, count(*) FROM postings GROUP BY term")
        total, count = self.db.execute("SELECT coalesce(sum(tokens),0), count(*) FROM skills WHERE ok=1").fetchone()
        self._set("total_tokens", str(total))
        self._set("count", str(count))
        self._set("digest", digest)

    # -- reading -----------------------------------------------------------------------------
    def has_skills(self) -> bool:
        return self.db.execute("SELECT 1 FROM skills WHERE ok=1 LIMIT 1").fetchone() is not None

    def count(self) -> int:
        if self.complete:
            return int(self._get("count") or 0)
        return self.db.execute("SELECT count(*) FROM skills WHERE ok=1").fetchone()[0]

    def total_tokens(self) -> int:
        if self.complete:
            return int(self._get("total_tokens") or 0)
        return self.db.execute("SELECT coalesce(sum(tokens),0) FROM skills WHERE ok=1").fetchone()[0]

    def document_frequency(self, terms: Iterable[str]) -> dict[str, int]:
        terms = list(terms)[:400]
        marks = ",".join("?" * len(terms))
        return dict(self.db.execute(f"SELECT term, n FROM df WHERE term IN ({marks})", terms).fetchall()) if terms else {}

    def vocabulary_near(self, prefix: str, limit: int = 3000) -> list[str]:
        """Indexed terms that start with `prefix`, for spelling correction."""
        return [r[0] for r in self.db.execute(
            "SELECT term FROM df WHERE term>=? AND term<? LIMIT ?", (prefix, prefix + "\U0010ffff", limit)
        ) if not r[0].startswith(CONCEPT_PREFIX)]

    def search(self, terms: list[str], limit: int = 60, *, include_body: bool = True) -> list[tuple[int, float]]:
        """(rowid, bm25) for the best lexical matches across pos/body/extra (neg weight = 0.0)."""
        specific = [t for t in terms if t not in GENERIC] or terms
        wanted = _unique(specific + [CONCEPT_PREFIX + c for t in specific for c in concepts_of(t)])
        frequency = self.document_frequency(wanted)
        if not self.complete:
            frequency = {t: frequency.get(t, 1) for t in wanted}
        ranked = sorted((t for t in wanted if frequency.get(t)), key=lambda t: (frequency[t], t))
        chosen, cost = [], 0
        for term in ranked[:24]:
            if chosen and cost + frequency[term] > MATCH_BUDGET:
                break
            chosen.append(term)
            cost += frequency[term]
        if not chosen:
            return []
        if self._fts:
            body_w = 1.6 if include_body else 0.0
            # Explicit column query avoids retrieving skills solely because a term sits in `neg`.
            parts = []
            for t in chosen:
                quoted = '"' + t.replace('"', '""') + '"'
                if include_body:
                    parts.append(f"{{pos body extra}} : {quoted}")
                else:
                    parts.append(f"{{pos extra}} : {quoted}")
            query = " OR ".join(parts)
            rows = self.db.execute(
                f"SELECT rowid, -bm25(fts, 3.0, {body_w}, 2.0, 0.0) FROM fts WHERE fts MATCH ? "
                f"ORDER BY bm25(fts, 3.0, {body_w}, 2.0, 0.0) LIMIT ?",
                (query, limit),
            ).fetchall()
            return [(row, float(score)) for row, score in rows]
        import math

        total = max(self.count(), 1)
        scores: dict[int, float] = {}
        for term in chosen:
            idf = math.log(1 + (total - frequency[term] + 0.5) / (frequency[term] + 0.5)) if frequency[term] <= total else 0.1
            for doc, tf in self.db.execute("SELECT doc, tf FROM postings WHERE term=? LIMIT ?", (term, MATCH_BUDGET)):
                scores[doc] = scores.get(doc, 0.0) + idf * tf * 2.2 / (tf + 1.2)
        return sorted(scores.items(), key=lambda item: -item[1])[:limit]

    def feature_rows(self, rows: list[int]) -> dict[int, tuple[str, dict, int]]:
        """rowid -> (skill id, features, body tokens)."""
        if not rows:
            return {}
        marks = ",".join("?" * len(rows))
        found = self.db.execute(
            f"SELECT rowid, file, features, tokens FROM skills WHERE ok=1 AND rowid IN ({marks})", rows
        )
        return {row: (file[:-3], json.loads(data), tokens) for row, file, data, tokens in found}

    def card_rows(self, rows: list[int]) -> dict[int, dict]:
        """Lightweight metadata + precomputed view chunks for Stage 2 reranking."""
        if not rows:
            return {}
        marks = ",".join("?" * len(rows))
        out: dict[int, dict] = {}
        for row, file, feat_raw, payload_raw, tokens in self.db.execute(
            f"SELECT rowid, file, features, payload, tokens FROM skills WHERE ok=1 AND rowid IN ({marks})", rows
        ):
            p = json.loads(payload_raw)
            f = json.loads(feat_raw)
            out[row] = {
                "id": file[:-3],
                "name": p["name"],
                "description": p["description"],
                "triggers_positive": p["triggers_positive"],
                "triggers_negative": p["triggers_negative"],
                "file_signals": p["file_signals"],
                "tokens": tokens,
                "features": f,
            }
        return out

    def get(self, skill_id: str) -> Skill | None:
        row = self.db.execute("SELECT payload FROM skills WHERE ok=1 AND file=?", (skill_id + ".md",)).fetchone()
        return Skill(path=self.registry_dir / f"{skill_id}.md", **json.loads(row[0])) if row else None

    def stamp(self, skill_id: str) -> tuple[int, int] | None:
        return self.db.execute("SELECT mtime, size FROM skills WHERE ok=1 AND file=?", (skill_id + ".md",)).fetchone()

    def body_tokens(self, skill_ids: list[str]) -> int:
        marks = ",".join("?" * len(skill_ids))
        query = f"SELECT coalesce(sum(tokens),0) FROM skills WHERE file IN ({marks})"
        return self.db.execute(query, [s + ".md" for s in skill_ids]).fetchone()[0]

    def rowids(self) -> list[int]:
        return [r[0] for r in self.db.execute("SELECT rowid FROM skills WHERE ok=1 ORDER BY rowid")]


def _read_ahead(folder: Path, names: list[str], deadline: float) -> Iterable[tuple[str, bytes | None]]:
    """Yield (name, content). Large batches are read by threads to overlap Windows open latency."""
    if len(names) <= 50:
        yield from ((name, None) for name in names)
        return
    from concurrent.futures import ThreadPoolExecutor

    def read(name: str) -> bytes | None:
        try:
            return read_bytes(folder / name)
        except OSError:
            return None

    with ThreadPoolExecutor(16) as pool:
        for start in range(0, len(names), 64):
            if time.monotonic() > deadline:
                return
            part = names[start : start + 64]
            yield from zip(part, pool.map(read, part))


def cache_file(registry_dir: Path, cache_dir: Path) -> Path:
    key = hashlib.blake2b(os.path.normcase(str(registry_dir)).encode("utf-8", "replace"), digest_size=8).hexdigest()
    return Path(cache_dir) / f"skills-{key}-v{SCHEMA_VERSION}.{TEXT_VERSION}.{SANITIZER_VERSION}.sqlite"


def _connect(path: str, wal: bool = True) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=_BUSY_MS / 1000, isolation_level=None, check_same_thread=False)
    if path != ":memory:" and wal:
        try:
            if db.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
                db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
        except sqlite3.DatabaseError:
            db.close()
            raise
    return db


def _discard(path: Path) -> bool:
    try:
        for suffix in ("-wal", "-shm", ""):
            target = Path(str(path) + suffix)
            if target.exists():
                target.unlink()
        return True
    except OSError:
        return False
