"""What was used: for each job, the skills SkillAsk found and the one it gave to the agent. Kept on this computer only.

It holds the start of the request, never the answers or a skill's text. SkillAsk knows what it handed over, not whether
the agent followed it, so nothing here claims that.
"""

from __future__ import annotations

import base64
import html
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import paths

FILE, PAGE = "used.jsonl", "used.html"
MAX_ASKED, MAX_TEXT, MAX_BYTES, SHOWN = 80, 300, 500_000, 50
GIVEN, NAMED, NONE, STOPPED, SMALL = "given", "named", "none", "stopped", "small"
LOOKS = Path(__file__).resolve().parent / "_used"
here: dict[str, dict[str, Any]] = {}  # the jobs of this process, oldest first. Works without the file too


def folder() -> Path:
    """One place for every copy of SkillAsk, so that the command finds what the MCP server wrote."""
    chosen = paths.setting("SKILLASK_LOG_DIR") or os.environ.get("SKILLASK_HOME")
    return paths.log_dir() if chosen else Path.home() / ".skillask" / "logs"


def off() -> bool:
    return paths.setting("SKILLASK_HISTORY").strip().lower() in ("off", "0", "no", "false")


def _plain(value: Any, most: int = MAX_TEXT) -> str:
    """One line without control characters. Names from GitHub are strangers' text."""
    line = " ".join("".join(c if c.isprintable() else " " for c in str(value or "")).split())
    return line if len(line) <= most else line[: most - 3].rstrip() + "..."


def note(job: str, asked: str, what: str, *, why: str = "", skill: dict[str, Any] | None = None, found: list[dict[str, Any]] | None = None) -> None:
    """Writes one job down. A job must never fail because of this, so problems with the file are ignored."""
    keep = ("name", "from", "about", "record", "url", "stars", "licence")
    small = lambda s, keys: {k: s[k] if k == "stars" else _plain(s[k]) for k in keys if s.get(k) not in (None, "")}
    line = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "job": job, "asked": _plain(asked, MAX_ASKED), "what": what, "why": _plain(why),
            "skill": small(skill, keep) if skill else None, "found": [small(s, ("name", "from", "url")) for s in found or []]}
    here.pop(job, None)
    here[job] = line
    if off():
        return
    try:
        path = folder() / FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > MAX_BYTES:
            os.replace(path, path.with_name(FILE + ".1"))
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, ensure_ascii=True) + "\n")
    except OSError:
        pass


def jobs(most: int = SHOWN) -> list[dict[str, Any]]:
    """Newest first. A job that was written twice counts once, as it ended."""
    try:
        lines = (folder() / FILE).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    last: dict[str, dict[str, Any]] = {}
    for text in lines:
        try:
            job = json.loads(text)
            datetime.fromisoformat(job["at"])
            usable = isinstance(job["found"], list) and isinstance(job["job"], str) and (job["skill"] is None or isinstance(job["skill"]["name"], str))
        except (ValueError, KeyError, TypeError):
            continue
        if usable:
            last.pop(job["job"], None)
            last[job["job"]] = job
    return list(last.values())[::-1][:most]


def clear() -> int:
    """Deletes the record and the page. Returns how many files that were."""
    gone = 0
    for name in (FILE, FILE + ".1", PAGE):
        try:
            (folder() / name).unlink()
            gone += 1
        except FileNotFoundError:
            pass
    return gone


# --------------------------------------------------------------------------- showing it


def headline(job: dict[str, Any]) -> str:
    return job["skill"]["name"] if job["skill"] else "No skill"


def sentence(job: dict[str, Any]) -> str:
    """What happened, in one sentence."""
    if job["what"] == GIVEN:
        return f"Given to your agent. It comes from {job['skill'].get('from', 'SkillAsk')}."
    if job["what"] == NAMED:
        return "Named to your agent, which could decide to read it or not."
    return job.get("why") or "Your agent worked without a skill."


def _when(job: dict[str, Any]) -> str:
    return datetime.fromisoformat(job["at"]).astimezone().strftime("%d %b %Y, %H:%M")


def _others(job: dict[str, Any]) -> list[dict[str, Any]]:
    picked = job["skill"] or {}
    return [s for s in job["found"] if (s.get("name"), s.get("from")) != (picked.get("name"), picked.get("from"))]


def _details(job: dict[str, Any]) -> list[str]:
    skill = job["skill"] or {}
    stars = [f"{skill['stars']} stars on GitHub"] if "stars" in skill else []
    return [_plain(t) for t in (skill.get("about"), skill.get("record"), *stars, skill.get("licence") and f"Licence: {skill['licence']}") if t]


def as_text(listed: list[dict[str, Any]]) -> str:
    if not listed:
        return "Nothing yet. Ask your agent to build something with SkillAsk, then look again." + (" (SKILLASK_HISTORY is off.)" if off() else "")
    out = []
    for job in listed:
        out += [f"{_when(job)}  {_plain(job['asked'])}", f"  Skill:       {_plain(headline(job))}", f"  {_plain(sentence(job))}"]
        out += [f"  {url}" for url in [_plain((job["skill"] or {}).get("url"))] if url]
        if others := _others(job):
            out.append("  Also found:  " + ", ".join(_plain(s.get("name")) for s in others))
        out.append("")
    return "\n".join(out).rstrip()


def _link(skill: dict[str, Any]) -> str:
    name, url = html.escape(_plain(skill.get("name"))), str(skill.get("url", ""))
    return f'<a href="{html.escape(url)}" rel="noreferrer">{name}</a>' if re.match(r"https://github\.com/[^\s]+\Z", url) else name


def _body(job: dict[str, Any]) -> str:
    text = lambda value: html.escape(_plain(value))
    others = _others(job)
    also = "".join(f"<li><b>{_link(s)}</b> <span>{text(s.get('from'))}</span></li>" for s in others)
    return (f"<p>{text(sentence(job))}</p>" + "".join(f"<p class=quiet>{text(line)}</p>" for line in _details(job))
            + (f"<h3>{'It also found' if job['skill'] else 'It found'}</h3><ul>{also}</ul>" if others else ""))


def as_page(listed: list[dict[str, Any]]) -> str:
    """One file without scripts. Everything that was recorded goes in as text."""
    font = lambda name: base64.b64encode((LOOKS / name).read_bytes()).decode("ascii")
    style = (LOOKS / "page.css").read_text(encoding="utf-8").replace("{{head}}", font("anybody.woff2")).replace("{{text}}", font("onest.woff2"))
    if listed:
        now, before = listed[0], listed[1:]
        top = (f"<p class=asked>You asked: {html.escape(_plain(now['asked']))}</p><h1>{_link(now['skill']) if now['skill'] else 'No skill'}</h1>"
               f"<div class=now>{_body(now)}<p class=quiet>{_when(now)}</p></div>")
        rows = "".join(f"<details><summary><span>{html.escape(_plain(j['asked']))}</span><b>{html.escape(_plain(headline(j)))}</b><time>{_when(j)}</time></summary>{_body(j)}</details>"
                       for j in before)
        rest = f"<h2>Before that</h2>{rows}" if rows else ""
    else:
        top, rest = "<h1>Nothing yet</h1><div class=now><p>Ask your agent to build something with SkillAsk. Then ask it which skill was used.</p></div>", ""
    return ('<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">'
            "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; style-src 'unsafe-inline'; font-src data:\">"
            f"<title>What SkillAsk used</title><style>{style}</style><header><p class=brand>SkillAsk</p>{top}</header><main>{rest}"
            "<p class=foot>This page is a file on your computer. It holds the start of each request, never your answers. "
            "It shows which skill your agent was given. SkillAsk can't see whether the agent followed it. "
            "To delete it all, run <code>skillask used --clear</code>, or delete the files <code>used.jsonl</code> and <code>used.html</code> in this folder.</p></main></html>")


def write_page() -> Path:
    path = folder() / PAGE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(as_page(jobs()), encoding="utf-8", newline="\n")
    return path
