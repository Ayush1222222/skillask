"""Finds skills on GitHub. Only runs after the person said yes, and only sends a few search words.

Pages are read with crawl4ai when it is installed (`pip install "crawl4ai>=0.9.7,<0.10"`), otherwise with Python itself.
A skill from GitHub is a stranger's text. It is cleaned, shown with its source, stars and licence, and used only
when the person picks it. Files that come with it are never downloaded or run.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from . import paths

API, RAW = "https://api.github.com", "https://raw.githubusercontent.com"
HOSTS = {"api.github.com", "raw.githubusercontent.com"}
# Large public skill collections. They are looked through on every search, next to what GitHub itself finds.
LIBRARIES = ("anthropics/skills", "wshobson/agents", "addyosmani/agent-skills", "obra/superpowers", "trailofbits/skills",
             "vercel-labs/agent-skills")
MOST_REPOS, MOST_READ, MOST_SHOWN = 10, 16, 6
MOST_BYTES, SKILL_BYTES = 12_000_000, 200_000
SECONDS, KEEP_FOR = 25, 24 * 3600

LIMIT = "GitHub's limit for searches without an account is used up; try again in an hour"
_REPO = re.compile(r"^(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$")
_WORD = re.compile(r"^[a-z][a-z0-9+#.-]{1,24}$")


class SearchError(Exception):
    """Says in plain words why the search gave nothing."""


def repo_name(text: str) -> str:
    """`owner/name` from a name or a GitHub link, or "" when it is neither."""
    match = _REPO.match(text.strip())
    return f"{match[1]}/{match[2]}" if match and match[2] not in (".", "..") else ""


def clean_words(words: list[str] | str) -> list[str]:
    """At most five plain words, so that a search can't carry a file path, an address or a sentence out."""
    text = words if isinstance(words, str) else " ".join(str(w) for w in words)
    return list(dict.fromkeys(w for w in text.lower().replace(",", " ").split() if _WORD.match(w)))[:5]


def _allowed(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.netloc in HOSTS


def has_crawl4ai() -> bool:
    return importlib.util.find_spec("crawl4ai") is not None


def _crawl(urls: list[str]) -> dict[str, dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="skillgate-crawl-", ignore_cleanup_errors=True) as folder:
        out = Path(folder) / "out.json"
        env = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG"}}
        env |= {"CRAWL4_AI_BASE_DIRECTORY": folder, "HOME": folder, "USERPROFILE": folder}
        subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("_crawl.py")), str(out), str(Path(folder) / "files")],
                       input=json.dumps({"urls": urls, "seconds": SECONDS}), text=True, encoding="utf-8", env=env, cwd=folder,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=SECONDS + 35, check=True)
        return json.loads(out.read_text(encoding="utf-8"))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _plain(urls: list[str]) -> dict[str, dict[str, Any]]:
    opener = urllib.request.build_opener(_NoRedirect)

    def read(url: str) -> dict[str, Any]:
        try:
            with opener.open(urllib.request.Request(url, headers={"User-Agent": "skillgate"}), timeout=SECONDS) as page:
                return {"status": page.status, "text": page.read(MOST_BYTES).decode("utf-8", "replace")}
        except urllib.error.HTTPError as error:
            error.close()
            return {"status": error.code, "text": ""}
        except (OSError, ValueError):
            return {"status": 0, "text": ""}

    with ThreadPoolExecutor(6) as pool:
        return dict(zip(urls, pool.map(read, urls), strict=True))


def fetch(urls: list[str]) -> dict[str, dict[str, Any]]:
    """{url: {"status", "text"}}. Only GitHub's two addresses are ever opened, and a redirect isn't followed."""
    if bad := [u for u in urls if not _allowed(u)]:
        raise SearchError(f"refused to open {bad[0][:80]}")
    if not urls:
        return {}
    got: dict[str, dict[str, Any]] = {}
    if has_crawl4ai():
        try:
            got = {url: page for url, page in _crawl(urls).items() if page["status"]}
        except (subprocess.SubprocessError, OSError, ValueError):
            pass
    missed = [u for u in urls if u not in got]  # no connection, or crawl4ai isn't there: one more try with Python itself
    return got | (_plain(missed) if missed else {})


def _kept(url: str) -> Path:
    return paths.home() / ".skillgate" / "cache" / "github" / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")


def _json(urls: list[str], get: Callable[[list[str]], dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """Answers from GitHub's API, kept for a day: without an account it allows 60 questions an hour."""
    got: dict[str, Any] = {}
    for url in urls:
        try:
            if time.time() - _kept(url).stat().st_mtime < KEEP_FOR:
                got[url] = json.loads(_kept(url).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    pages = get([u for u in urls if u not in got])
    for url, page in pages.items():
        try:
            got[url] = json.loads(page["text"]) if page["status"] == 200 else {"status": page["status"]}
        except ValueError:
            got[url] = {"status": 0}
        if page["status"] == 200:
            try:
                _kept(url).parent.mkdir(parents=True, exist_ok=True)
                _kept(url).write_text(json.dumps(got[url]), encoding="utf-8")
            except OSError:
                pass
    return got


def _repo(item: dict[str, Any]) -> dict[str, Any]:
    licence = (item.get("license") or {}).get("spdx_id")
    return {"repo": str(item.get("full_name", "")), "stars": int(item.get("stargazers_count") or 0), "branch": str(item.get("default_branch") or "main"),
            "licence": licence if licence and licence != "NOASSERTION" else "no standard licence"}


def _stems(text: str) -> set[str]:
    """Word stems, and the ideas behind them, so that "slow" also finds "performance"."""
    from router.text import concepts_of, stem, tokenize

    words = set(tokenize(text)) | {stem(w) for w in re.findall(r"[a-z0-9+#]+", text.lower())}
    return words | {concept for w in words for concept in concepts_of(w)}


def _repos(words: list[str], repo: str, get: Any) -> list[dict[str, Any]]:
    if repo:
        url = f"{API}/repos/{repo}"
        item = _json([url], get)[url]
        if "full_name" not in item:
            status = item.get("status")
            raise SearchError(LIMIT if status in (403, 429)
                              else f"GitHub has no public repo called {repo}, or it was renamed")
        return [_repo(item)]
    known = quote(" ".join(f"repo:{r}" for r in LIBRARIES))
    searches = [f"{API}/search/repositories?q={known}&per_page={len(LIBRARIES)}"]
    searches += [f"{API}/search/repositories?q={quote(q)}&sort=stars&per_page=4"
                 for q in dict.fromkeys((f"{' '.join(words[:2])} skill claude", f"{words[0]} topic:claude-skills"))]
    answers = _json(searches, get)
    found = {r["repo"]: r for url in searches for item in answers[url].get("items", []) if (r := _repo(item))["repo"]}
    if not found:
        limited = any(answers[u].get("status") in (403, 429) for u in searches)
        raise SearchError(LIMIT if limited else "GitHub could not be reached")
    return list(found.values())[:MOST_REPOS]


def _read_skill(text: str) -> tuple[str, str, str, int] | None:
    """(name, description, text, number of removed passages), all cleaned."""
    from router.registry import SkillFormatError, read_raw
    from router.sanitizer import sanitize, sanitize_line

    data = text.encode("utf-8")
    if len(data) > SKILL_BYTES:
        return None
    try:
        meta, body = read_raw(Path("SKILL.md"), data)
    except (SkillFormatError, ValueError, RecursionError):
        return None
    clean, removed = sanitize(body)
    return sanitize_line(str(meta.get("name") or ""), 100), sanitize_line(str(meta.get("description") or ""), 600), clean.strip(), len(removed)


def find(words: list[str] | str, repo: str = "", get: Callable[[list[str]], dict[str, dict[str, Any]]] | None = None) -> list[dict[str, Any]]:
    """The best matches, best first: [{key, name, about, repo, url, stars, licence, removed, text}]."""
    get, words = get or fetch, clean_words(words)
    if not words:
        raise SearchError("there are no plain words to search for")
    want = {w: _stems(w) for w in words}
    repos = _repos(words, repo, get)
    trees = {f"{API}/repos/{r['repo']}/git/trees/{quote(r['branch'], safe='')}?recursive=1": r for r in repos}
    paths_found = []
    listed = _json(list(trees), get)
    if not any("tree" in tree for tree in listed.values()):
        raise SearchError(LIMIT if any(tree.get("status") in (403, 429) for tree in listed.values()) else "GitHub could not be reached")
    for url, tree in listed.items():
        for entry in tree.get("tree", []) if isinstance(tree.get("tree"), list) else []:
            path = str(entry.get("path", ""))
            if path.rsplit("/", 1)[-1] == "SKILL.md" and entry.get("type") == "blob" and 0 < int(entry.get("size") or 0) <= SKILL_BYTES:
                r = trees[url]
                names = _stems(r["repo"].split("/")[1] if path == "SKILL.md" else " ".join(path.split("/")[-3:-1]))
                paths_found.append((sum(bool(s & names) for s in want.values()), r["stars"], path, r))
    if not paths_found:
        raise SearchError(f"{repo} has no SKILL.md files" if repo else "no skills were found for those words")
    # One repo can hold thousands of skills with similar names, so each gets at most four places.
    chosen, per_repo = [], {}
    for hits, _, path, r in sorted(paths_found, key=lambda p: (-p[0], -p[1], len(p[2]))):
        if (hits or repo) and (repo or per_repo.get(r["repo"], 0) < 4) and len(chosen) < MOST_READ:
            per_repo[r["repo"]] = per_repo.get(r["repo"], 0) + 1
            chosen.append((f"{RAW}/{r['repo']}/{quote(r['branch'], safe='')}/{quote(path)}", path, r))
    pages = get([url for url, _, _ in chosen])
    if chosen and not any(page["status"] == 200 for page in pages.values()):
        raise SearchError("the skills were found, but GitHub did not let them be read")
    ranked, seen = [], set()
    for url, path, r in chosen:
        skill = _read_skill(pages[url]["text"]) if pages.get(url, {}).get("status") == 200 else None
        if not skill or not skill[2] or (skill[0], skill[1]) in seen:
            continue
        name, about, text, removed = skill
        seen.add((name, about))
        in_name, in_about = _stems(name), _stems(about)
        score = sum(2 * bool(s & in_name) + bool(s & in_about) for s in want.values()) / (3 * len(want))
        if score:
            ranked.append((score + 0.02 * math.log10(r["stars"] + 1), {
                "name": name or path.split("/")[-2], "about": about, "repo": r["repo"], "url": f"https://github.com/{r['repo']}/blob/{r['branch']}/{quote(path)}",
                "stars": r["stars"], "licence": r["licence"], "removed": removed, "text": text}))
    if not ranked:
        raise SearchError("no skill there matches those words")
    shown: list[dict[str, Any]] = []
    for _, skill in sorted(ranked, key=lambda s: -s[0]):
        if repo or sum(s["repo"] == skill["repo"] for s in shown) < 3:  # a choice between sources, not five from one
            shown.append(skill)
    return [{"key": f"github-{n}"} | skill for n, skill in enumerate(shown[:MOST_SHOWN], 1)]
