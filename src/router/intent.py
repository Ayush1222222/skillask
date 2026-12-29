"""Pre-filter intent gate and compound-prompt clause splitter.

1. Rejects automated/background agent status reports and pure non-request noise before retrieval.
2. Flags pure conceptual Q&A prompts ("explain what X means", "what is the command to...") so
   skills without explicit Q&A intent abstain unless the prompt requests real work.
3. Splits multi-intent prompts into up to 3 distinct clauses so hybrid retrieval covers every half
   of a compound request instead of letting rare keywords from one clause drown out the other.
"""
from __future__ import annotations

import re

from .models import Record
from .text import GENERIC, tokenize

MAX_CLAUSES = 3

# Automated system / background-agent / telemetry envelopes that are never user requests.
_SYSTEM_NOISE = (
    re.compile(r"(?is)^\s*<system[_-](?:message|reminder|notification)>.*</system[_-](?:message|reminder|notification)>\s*$"),
    re.compile(r"(?i)^\s*\[message\]\s+timestamp=\S+\s+sender=\S+"),
    re.compile(r"(?i)^\s*task\s+id\s+[\"']?[\w./-]+[\"']?\s+(?:finished|completed|failed|exited)\b"),
    re.compile(r"(?i)^\s*(?:background\s+task|subagent|agent)\s+[\"']?[\w./-]+[\"']?\s+(?:status|completed|finished|failed|reported)\b"),
    re.compile(r"(?i)^\s*\{\s*\"(?:event|status|type|sender|task_id|notification)\"\s*:"),
    re.compile(r"(?i)^\s*(?:stdout|stderr|command\s+exited\s+with\s+code\s+\d+)\s*:"),
)

# Blocks that tools add around or instead of what the person typed. Only these names are removed,
# because people paste HTML, JSX and XML that the request is about.
_ENVELOPES = (
    "task-notification", "system-reminder", "system-message", "system-notification", "system_reminder", "system_message",
    "system_notification", "local-command-stdout", "local-command-stderr", "local-command-caveat", "browser_instruction",
    "ci-monitor-event", "side-sessions-event",
)
_INTERRUPTED = re.compile(r"\[Request interrupted by user[^\]\n]{0,40}\]")
_CONTINUED = "This session is being continued from a previous conversation"

# Pure conceptual Q&A / one-shot command or formula lookup phrasing.
_QA_LEAD = re.compile(
    r"(?i)^\W*(?:"
    r"explain\s+(?:what|how|why|the\s+difference|this\s+term|in\s+simple)"
    r"|what(?:'s|\s+is|\s+are|\s+does|\s+would|\s+was|\s+were)\s+(?:a|an|the|this|that)?\s*(?:difference|meaning|definition|purpose|formula|command|syntax|plural|capital|time|shortcut|flag|option)"
    r"|what\s+(?:command|formula|flag|git\s+command|sql\s+command|shell\s+command|function|method|shortcut)\b"
    r"|is\s+there\s+a\s+(?:way|command|flag|formula|shortcut)\s+to\b"
    r"|can\s+you\s+explain\s+(?:what|how|why)\b"
    r"|define\s+"
    r"|tell\s+me\s+(?:what|who|when|where|why|the\s+difference)\b"
    r"|who(?:'s|\s+is|\s+wrote|\s+won)\b"
    r"|when\s+(?:was|did|is)\b"
    r"|how\s+(?:do\s+you\s+say|do\s+people|many|much|old|far|long\s+does\s+it)\b"
    r"|translate\s+"
    r")"
)
_QA_ANYWHERE = re.compile(
    r"(?i)(?:"
    r"\b(?:what(?:'s|\s+is)\s+the\s+(?:[\w-]+\s+){0,2}command\s+to\b)"
    r"|\bwhat\s+formula\s+would\b"
    r"|\bexplain\s+what\s+(?:a|an|the)\s+.{3,60}\bmeans?\b"
    r"|\bis\s+there\s+a\s+way\s+to\s+(?:roll\s+back|undo|revert|check|list|see|find|show|remove)\b"
    r"|\bany\s+idea\s+why\b"
    r")"
)
# Explicit requests for edits, creation, auditing, architecture, or fixing real problems.
_ACTION_REQUEST = re.compile(
    r"(?i)\b(?:"
    r"build|create|write|draft|implement|refactor|rewrite|optimize|optimise|harden|secure|lock\s+down"
    r"|add|fix|update|migrate|audit|review|set\s+up|setup|configure|deploy|shrink|slim|memoize"
    r"|make\s+(?:me|it|this|our|the|sure)|can\s+you\s+(?:fix|build|write|add|review|harden|audit|refactor|rewrite|check|look\s+at|find|draft)"
    r"|could\s+you\s+(?:fix|build|write|add|review|harden|audit|refactor|rewrite|check|look\s+at|find|draft)"
    r"|please\s+(?:fix|build|write|add|review|harden|audit|refactor|rewrite|slim|clean|sort|plan)"
    r"|sort\s+it\s+out|plan\s+the|help\s+me\s+(?:decide|design|plan|structure|pick|choose)"
    r"|where\s+do\s+i\s+start|how\s+do\s+we\s+(?:do|fix|handle|prevent|avoid)\b"
    r"|how\s+should\s+(?:i|we)\s+(?:be\s+|invalidate|structure|design|handle|organize|save|split|fix|migrate)"
    r"|i(?:'d|\s+would)\s+like\s+(?:something|a|an|to)|i\s+want\s+(?:something|a|an|everyone|to)"
    r")\b"
)
# Simple standalone function/script creation with no domain problem (e.g. arithmetic or toy helper).
_PURE_CONCEPT_END = re.compile(r"(?i)\b(?:means?|stand\s+for|definition|difference\s+between|instead\s*\?|in\s+standup|keep[s]?\s+mentioning)\b")

# Compound-prompt clause boundary patterns.
_MULTI_MARKER = re.compile(
    r"(?i)(?:"
    r"(?:^|\n)\s*\d+[.)]\s+"
    r"|(?:^|\n)\s*[-*]\s+"
    r"|\btwo\s+things\s*:"
    r"|;\s*(?:and\s+)?(?:then\s+)?"
    r"|\.\s+(?:also|and\s+also|after\s+that|next|then|separately|meanwhile|on\s+the\s+[\w\s-]{2,25}\s+side|plus|second(?:ly)?|in\s+addition)\b[,:]?\s*"
    r"|,\s+(?:and\s+also|and\s+then|plus|also)\s+"
    r"|\s+and\s+(?:also|then)\s+"
    r"|\s+also\s+"
    r"|\bfor\s+both\b|\bfix\s+both\b|\blook\s+at\s+both\b"
    r")"
)
_SENTENCE_SPLIT = re.compile(r"(?:(?<=[.!?])\s+|\n+|;\s*)")
_CLAUSE_PREFIX_LEAD = re.compile(r"(?i)^(?:(?:and|also|then|after\s+that|plus|second(?:ly)?|meanwhile|separately|in\s+addition|first(?:ly)?)\b[,:\s]*)+")
_CONTEXT_PREAMBLE = re.compile(r"(?i)^[^:;]{1,80}(?:two\s+things|following|here(?:'s| are)\s+what|tasks?)\s*:\s*")
_OUTPUT_DEST_CLAUSE = re.compile(
    r"(?i)^(?:save|put|write|place|store|output)\s+(?:it|this|that|them|any\b[^.]{0,40}|the\s+(?:result|output|file|changes|code))\s+(?:as|in|into|to|at)\s+[\w./\\-]+(?:\s+|$)"
)


class IntentSignal(Record):
    reject_reason: str | None = None
    is_system_noise: bool = False
    is_conceptual_qa: bool = False
    is_multi_cue: bool = False
    has_action: bool = False


def strip_envelopes(prompt: str) -> str:
    """What the person typed, without complete tool-made blocks. Empty when nothing is left."""
    for name in _ENVELOPES:
        opening, closing, kept, at = f"<{name}", f"</{name}>", [], 0
        while (start := prompt.find(opening, at)) >= 0:
            after = start + len(opening)
            if prompt[after : after + 1] not in (">", " ", "\n", "\r", "\t"):  # a longer tag name
                kept.append(prompt[at:after])
                at = after
                continue
            end = prompt.find(closing, after)
            if end < 0:
                break
            kept += [prompt[at:start], "\n"]
            at = end + len(closing)
        if kept:
            prompt = "".join(kept) + prompt[at:]
    prompt = _INTERRUPTED.sub(" ", prompt)
    return "" if prompt.lstrip().startswith(_CONTINUED) else prompt


def is_system_noise(prompt: str) -> bool:
    """True when the text looks like an automated status/notification envelope, not a user prompt."""
    stripped = prompt.strip()
    if not stripped:
        return False
    if any(p.search(stripped[:800]) for p in _SYSTEM_NOISE):
        # Allow if a human appended an actual request after a short status line.
        if "\n" in stripped:
            tail = stripped.split("\n", 1)[1].strip()
            if tail and _ACTION_REQUEST.search(tail) and not tail.startswith(("{", "[", "<")):
                return False
        return True
    # Pure key=value log lines or automated status summaries with no first/second-person request.
    if stripped.count("=") >= 4 and len(stripped.splitlines()) >= 2 and not _ACTION_REQUEST.search(stripped):
        return True
    return False


def classify_intent(prompt: str) -> IntentSignal:
    """Classify prompt intent for pre-filtering and calibrated abstention."""
    text = (prompt or "").strip()
    if not text:
        return IntentSignal(reject_reason="empty_prompt")
    if is_system_noise(text):
        return IntentSignal(reject_reason="system_noise", is_system_noise=True)

    # Pure arithmetic / single-number / punctuation-only prompts.
    if re.fullmatch(r"[\s0-9+\-*/^().,?!:;=_]+", text):
        return IntentSignal(reject_reason="non_language")

    has_action = bool(_ACTION_REQUEST.search(text))
    # Question-only lookup ("what is the command to...", "explain what X means...", "what formula...").
    qa_match = bool(_QA_LEAD.match(text) or _QA_ANYWHERE.search(text))
    # If a prompt ends in a conceptual cue like "means" / "in standup" / "what formula", treat as Q&A
    # even when soft phrasing like "could you explain" is present.
    pure_concept = bool(_PURE_CONCEPT_END.search(text)) and not re.search(
        r"(?i)\b(?:rewrite|refactor|implement|harden|build|create|write|fix|add|migrate|audit|set\s+up|lock\s+down|optimize|optimise)\b",
        text,
    )
    # "What is the command to ...?" / "Is there a way to ...?" without a concrete repo/file/edit verb.
    lookup_only = qa_match and (
        not has_action
        or pure_concept
        or bool(re.search(r"(?i)^\W*(?:can|could)\s+you\s+explain\b", text))
    )
    # Distinguish "our X is broken, any idea why?" from "is there a way to undo a commit?"
    # Even a debugging question that has zero request to modify/design/audit stays soft-flagged so
    # an unambiguous cross-encoder match can still pass, while weak lexical hijacks get filtered.
    multi_cue = bool(_MULTI_MARKER.search(text))
    return IntentSignal(
        reject_reason=None,
        is_system_noise=False,
        is_conceptual_qa=lookup_only,
        is_multi_cue=multi_cue,
        has_action=has_action,
    )


def _content_set(text: str) -> set[str]:
    return {t for t in tokenize(text) if t not in GENERIC}


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def split_clauses(prompt: str, max_clauses: int = MAX_CLAUSES) -> list[str]:
    """Split a compound prompt into distinct sub-clauses (1..max_clauses).

    Returns `[prompt]` when the prompt expresses a single coherent request. Splits only when
    distinct sub-clauses each carry enough specific content words and low mutual overlap.
    """
    text = (prompt or "").strip()
    if not text:
        return []
    # Short prompts are almost always single-intent.
    if len(text.split()) < 8:
        return [text]

    # Strip a short multi-task preamble ("Two things for X: ...").
    cleaned = _CONTEXT_PREAMBLE.sub("", text, count=1).strip() or text

    # First pass: split on explicit multi-task conjunctions/markers when present.
    raw_parts: list[str]
    explicit_split = re.split(
        r"(?i)(?:;\s*(?:and\s+)?|\n+\s*(?:\d+[.)]|[-*])\s+|\.\s+(?:also|and\s+also|after\s+that|on\s+the\s+[\w\s-]{2,25}\s+side|meanwhile|separately|second(?:ly)?)\b[,:\s]*|\s+and\s+(?:also|then)\s+|,\s+(?:and\s+also|and\s+then|also)\s+|\s+\balso\b[,:\s]+)",
        cleaned,
    )
    if len(explicit_split) >= 2:
        raw_parts = [p.strip(" \t\r\n,;:.") for p in explicit_split if p.strip(" \t\r\n,;:.")]
    else:
        raw_parts = [p.strip(" \t\r\n,;:.") for p in _SENTENCE_SPLIT.split(cleaned) if p.strip(" \t\r\n,;:.")]

    if len(raw_parts) <= 1:
        # Try splitting on " and " if both halves are substantial clauses (>= 5 words each).
        if " and " in cleaned.lower():
            halves = re.split(r"(?i)\s+and\s+", cleaned)
            if len(halves) == 2 and all(len(h.split()) >= 5 for h in halves):
                if _jaccard(_content_set(halves[0]), _content_set(halves[1])) < 0.45:
                    return [h.strip() for h in halves]
        return [text]

    # Keep only substantive, distinct clauses; fold tiny fragments into neighbors.
    merged: list[str] = []
    for part in raw_parts:
        part = _CLAUSE_PREFIX_LEAD.sub("", part).strip()
        if not part:
            continue
        is_output_note = bool(_OUTPUT_DEST_CLAUSE.match(part)) and len(part.split()) <= 14
        if len(part.split()) < 4 or len(_content_set(part)) < 2 or is_output_note:
            if merged:
                merged[-1] = f"{merged[-1]}. {part}"
            else:
                merged.append(part)
        else:
            merged.append(part)

    if len(merged) <= 1:
        return [text]

    # Deduplicate/merge adjacent clauses that describe the same technical topic.
    deduped: list[str] = [merged[0]]
    for part in merged[1:]:
        prev_terms = _content_set(deduped[-1])
        curr_terms = _content_set(part)
        if _jaccard(prev_terms, curr_terms) >= 0.55:
            deduped[-1] = f"{deduped[-1]}. {part}"
        else:
            deduped.append(part)

    if len(deduped) <= 1:
        return [text]

    # If there are more than max_clauses distinct clauses, keep the longest/most specific ones
    # while preserving original order.
    if len(deduped) > max_clauses:
        keep_idx = sorted(
            range(len(deduped)),
            key=lambda i: (-len(_content_set(deduped[i])), i),
        )[:max_clauses]
        deduped = [deduped[i] for i in sorted(keep_idx)]
    return deduped


# --- what kind of task is it? ------------------------------------------------------------
# "Build me a site for X" is one kind of task whatever X is, but topic matching sees only X.
BUILD_SKILL = "bold-full-build"
_THING = (
    r"(?:(?!(?:for|of|to|in|on|with|from|that|which|the|this|my|our|your|his|her|their|cli|docker|terraform|test|command[- ]line|desktop|old|current|existing)\b)[\w'’&()/-]+,?\s+){0,6}?"
    r"(?:web\s?-?sites?|sites?|web\s?-?pages?|web\s?-?(?:apps?|tools?)|(?:landing|launch|home|sales|event|product|pricing|one)[\s-]?pages?(?:\s+(?:web)?site)?|dashboards?|portfolios?|full[\s-]?stack\s+\w+|apps?)\b"
    r"(?!['’]s|\s+(?:scrapers?|crawlers?|cop(?:y|ies)|tests?|headlines?|text|content|components?|quer(?:y|ies)|audits?|names?|ideas?|store|logos?|icons?|builders?|maps?|migrations?|titles?|slogans?))"
)
_BUILD = re.compile(
    r"\b(?:make|build|create|design|develop|code|generate|needs?|wants?|give|(?:i['’]?d|would|we['’]?d)\s+(?:like|love)|looking\s+for|put\s+together|set\s+up|whip\s+up)\s+(?:(?:me|us|him|her|them|up|out)\s+)?"
    r"(?:an?|another|one|some|new)\s+" + _THING, re.I)
# "website for my running club", "small web app where people log their climbs": a whole request without a verb
_BARE = re.compile(r"^\W*(?:(?:hi|hey|hello|ok|okay|so|please|pls)\W+)*(?:(?:an?|new)\s+)?" + _THING + r"\s+(?:for|where|that|to\s+(?:track|show|manage|let|help|collect|sell|book))\b", re.I)
_ASKING = re.compile(r"^\W*(?:(?:so|and|but|ok|okay|hey|also|anyway)\W+)*(?:is|are|was|do|does|did|should|shall|how|what|which|why|when|where|who|whose|would\s+(?:it|a|we|i)|if)\b", re.I)
_NOT_NOW = re.compile(r"\b(?:don'?t|do\s+not|didn'?t|doesn'?t|never|stop|not|no\s+need|without|before|instead\s+of|someday|later)\b", re.I)
_PLAIN_LOOK = re.compile(r"\b(?:generic|slop|templates?|templated|calm\w*|ai[\s-](?:made|generated|looking)|chatgpt|machine[\s-]\w+|distinctive|like\s+every\s+other)\b", re.I)


def is_build_request(prompt: str) -> bool:
    """True if somebody asks for a new site, page or app to be made. Questions and "not yet" don't count.

    A request that rejects the usual AI look is left to the topic matching, which has a skill for it.
    """
    text = prompt[:4000]
    if _PLAIN_LOOK.search(text):
        return False
    if _BARE.match(text) and not re.search(r"\?\s*$", text.split("\n")[0]):
        return True
    for match in _BUILD.finditer(text):
        clause = re.split(r"[.!?;\n]|,\s*(?=(?:should|what|how|which)\b)", text[: match.start()])[-1]
        if not _ASKING.search(clause + match.group()) and not _NOT_NOW.search(clause):
            return True
    return False


_MAKING = re.compile(r"\b(?:make|build|create|design|develop|code|generate|need|want)\b", re.I)


def may_be_build_request(prompt: str) -> bool:
    """Looser check for a match found by topic: somebody, outside a question, wants something made."""
    for part in re.split(r"[.!?;\n]+", prompt[:4000]):
        found = _MAKING.search(part)
        if found and not _ASKING.search(part) and not _NOT_NOW.search(part[: found.start()]):
            return True
    return False


# --- is it one tiny edit? ----------------------------------------------------------------
# "Change the port from 3000 to 3001" names a topic, but no skill makes it better. Reading one costs time and tokens.
_TINY = re.compile(
    r"^\W*(?:(?:hi|hey|hello|ok|okay|so|please|pls|can\s+(?:you|u)|could\s+(?:you|u)|just|quickly|now)\W+)*"
    r"(?:in\s+(?:the\s+)?[`'\"]?[\w./\\-]+[`'\"]?(?:\s+file)?\s*,?\s+)?(?:please\s+|just\s+)?"
    r"(?:"
    r"rename\b.{1,80}\bto\b"
    r"|(?:change|set|bump|update|switch|swap|replace|raise|lower|increase|decrease)\b.{1,90}(?:\bto\b|\bwith\b|->|=>|\u2192)\s*[`'\"]?[\w.#$%:/=-]+"
    r"|(?:fix|correct)\b.{0,30}\b(?:typo|spelling|misspell\w*)\b"
    r"|(?:delete|remove|drop)\b.{0,30}\b(?:unused\s+(?:import|variable)|import|comment|line|semicolon|blank\s+line|console\.log|print)\b"
    r"|(?:add|put|insert)\b.{0,20}\b(?:console\.log|print\s*\(|comment|semicolon|newline|comma|import)"
    r")", re.I | re.S)
_NOT_TINY = re.compile(
    r"\b(?:all|every\w*|each|whole|entire|across|throughout|tables?|columns?|schema|migrat\w*|databases?|prod(?:uction)?|live|safely|without|refactor\w*"
    r"|strict|slow\w*|secure\w*|tests?\s+for|why|then|also|make\s+sure|so\s+that|because|design|theme|redesign|convert|rewrite|framework|library|any)\b", re.I)


def is_small_edit(prompt: str) -> bool:
    """True for one short, fully described edit, such as a new number, a new name or a typo."""
    text = prompt.strip()
    return len(text.split()) <= 25 and bool(_TINY.match(text)) and not _NOT_TINY.search(text)
