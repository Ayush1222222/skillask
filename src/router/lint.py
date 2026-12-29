"""Stage 4: find skills that will misroute, before they are deployed.

Everything here is judged from wording and simulated routing. The `kind` field is only checked for a
valid value and never used as evidence, so a "distractor" label neither causes nor hides a finding.

Work is roughly linear in registry size: pairs are compared only if they share an uncommon word, and
routing simulations go through the search index.
"""
from __future__ import annotations

import os
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import RouterConfig
from .index import Index
from .registry import ID_PATTERN, SkillFormatError, read_raw
from .sanitizer import sanitize
from .scoring import Query, rank
from .text import GENERIC
from .workspace import Workspace

MAX_POSTINGS = 200      # a word in more skills than this says nothing about a pair
MAX_SIMULATED = 2000    # skills whose triggers are routed; larger registries are sampled evenly
OVERLAP_LIMIT = 0.5
AST_CHECKS = {
    "bare_except", "mutable_default_arg", "eval_or_exec", "subprocess_shell_true", "sql_string_building",
    "http_call_without_timeout", "print_call", "assert_in_production", "async_blocking_sleep",
}
RULE_TYPES = {"regex", "regex_max", "regex_required", "python_ast"}
_CATCH_ALL = re.compile(
    r"(?i)\b(?:any(?:thing)?|everything|all kinds|all sorts|general(?:[- ]purpose)?|whatever|every(?: kind)?|various"
    r"|helps? (?:you )?(?:with|write)|assists? with|related to)\b"
)


@dataclass
class LintFinding:
    level: str  # "error" | "warning"
    code: str
    skills: list[str] = field(default_factory=list)
    message: str = ""


def _error(code: str, skill: str, message: str) -> LintFinding:
    return LintFinding("error", code, [skill], message)


def _warning(code: str, skills: list[str], message: str) -> LintFinding:
    return LintFinding("warning", code, skills, message)


def _string_list(meta: dict[str, Any], key: str) -> list[str] | None:
    value = meta.get(key)
    return value if isinstance(value, list) and all(isinstance(item, str) for item in value) else None


def _check_schema(skill: str, meta: dict[str, Any], body: str) -> list[LintFinding]:
    found = []
    if meta.get("id") != skill:
        found.append(_error("schema", skill, f"id is {meta.get('id')!r} but the file is named {skill}.md"))
    for key in ("name", "description"):
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            found.append(_error("schema", skill, f"{key} must be a non-empty string"))
    if meta.get("kind") not in ("skill", "distractor"):
        found.append(_error("schema", skill, "kind must be skill or distractor"))
    for key in ("triggers_positive", "triggers_negative", "file_signals"):
        if _string_list(meta, key) is None:
            found.append(_error("schema", skill, f"{key} must be a list of strings"))
    positives, negatives = _string_list(meta, "triggers_positive") or [], _string_list(meta, "triggers_negative") or []
    if not 6 <= len(positives) <= 12:
        found.append(_warning("trigger-count", [skill], f"{len(positives)} positive triggers; 6 to 12 are expected"))
    if not negatives:
        found.append(_warning("missing-negatives", [skill], "no triggers_negative, so nothing marks where this skill stops"))
    for text in negatives:
        if not text.lower().startswith("do not route here if"):
            found.append(_warning("negative-format", [skill], f'negative trigger should start with "Do NOT route here if": {text[:80]}'))
    if not 1500 <= len(body) <= 6000:
        found.append(_warning("body-length", [skill], f"body has {len(body)} characters; 1500 to 6000 are expected"))
    return found


def _nested_repeats(pattern: str, flags: int) -> str:
    """"certain" for (a+)+, "possible" for (a+b)*, "" otherwise.

    With a mandatory item beside the inner repeat, matching is usually linear, but only if the two
    cannot match the same text, which this check does not try to prove.
    """
    try:
        from re import _constants as constants
        from re import _parser as parser

        tree = parser.parse(pattern, flags)
    except Exception:  # noqa: BLE001 - private API, so losing this check must be harmless
        return ""
    repeats = {constants.MAX_REPEAT, constants.MIN_REPEAT}
    worst = ""

    def contains_repeat(node: Any) -> bool:
        if isinstance(node, parser.SubPattern):
            return any(contains_repeat(item) for item in node.data)
        if isinstance(node, tuple) and len(node) == 2:
            if node[0] in (constants.ASSERT, constants.ASSERT_NOT):
                return False  # consumes nothing, so it cannot multiply the outer repeat
            if node[0] in repeats:
                low, high, inner = node[1]
                return high is constants.MAXREPEAT or high > 100 or contains_repeat(inner)
        if isinstance(node, (tuple, list)):
            return any(contains_repeat(item) for item in node)
        return False

    def required(node: Any) -> bool:
        return isinstance(node, tuple) and node[0] in (constants.LITERAL, constants.NOT_LITERAL, constants.IN, constants.ANY)

    def walk(node: Any) -> None:
        nonlocal worst
        if isinstance(node, parser.SubPattern):
            for item in node.data:
                walk(item)
        elif isinstance(node, tuple) and len(node) == 2 and node[0] in repeats:
            _, high, inner = node[1]
            if (high is constants.MAXREPEAT or high > 100) and contains_repeat(inner):
                body = inner
                while len(body.data) == 1 and body.data[0][0] is constants.SUBPATTERN:
                    body = body.data[0][1][-1]
                if any(required(item) for item in body.data):
                    worst = worst or "possible"
                else:
                    worst = "certain"
            walk(inner)
        elif isinstance(node, (tuple, list)):
            for item in node:
                walk(item)

    walk(tree)
    return worst


def _check_rule(skill: str, rule: Any, seen: set[str]) -> list[LintFinding]:
    if not isinstance(rule, dict):
        return [_error("bad-rule", skill, "a verification rule is not a mapping")]
    name = str(rule.get("id") or "?")
    found = []

    def bad(message: str) -> None:
        found.append(_error("bad-rule", skill, f"rule {name}: {message}"))

    if name == "?":
        bad("missing id")
    if name in seen:
        bad("duplicate id")
    seen.add(name)
    kind = rule.get("type")
    if kind not in RULE_TYPES:
        bad(f"unknown type {kind!r}")
        return found
    files = rule.get("files")
    if not isinstance(files, list) or not files or not all(isinstance(f, str) for f in files):
        bad("files must be a non-empty list of globs")
    elif kind == "python_ast" and not all(f.endswith((".py", ".pyi", "*")) for f in files):
        bad("a python_ast rule must apply to *.py files")
    if not isinstance(rule.get("message"), str) or not rule["message"].strip():
        bad("missing message")
    if rule.get("severity") not in ("error", "warning"):
        bad("severity must be error or warning")
    if kind == "python_ast":
        if rule.get("check") not in AST_CHECKS:
            bad(f"unknown check {rule.get('check')!r}")
        return found
    pattern, letters = rule.get("pattern"), str(rule.get("flags") or "")
    if not isinstance(pattern, str) or not pattern:
        bad("missing pattern")
        return found
    if set(letters) - set("ims"):
        bad(f"flags {letters!r} are not a subset of 'ims'")
        return found
    limit = rule.get("max", 0)
    if kind == "regex_max" and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 0):
        bad("regex_max needs a non-negative integer max")
        return found
    flags = sum({"i": re.I, "m": re.M, "s": re.S}[c] for c in set(letters))
    try:
        regex = re.compile(pattern, flags)
    except (re.error, OverflowError, RecursionError) as error:
        bad(f"pattern does not compile: {error}")
        return found
    nested = _nested_repeats(pattern, flags)
    if nested == "certain":
        found.append(_error("slow-regex", skill, f"rule {name}: nested unbounded quantifiers can backtrack exponentially"))
        return found  # do not run it
    if nested:
        found.append(_warning("slow-regex", [skill], f"rule {name}: nested quantifiers; check that they cannot match the same text"))

    def violates(text: str) -> bool:
        if kind == "regex_required":
            return not regex.search(text)
        return sum(1 for _ in regex.finditer(text)) > (limit if kind == "regex_max" else 0)

    for key, expected in (("bad_example", True), ("good_example", False)):
        example = rule.get(key)
        if not isinstance(example, str):
            bad(f"missing {key}")
        elif violates(example[:20_000]) is not expected:
            bad(f"{key} {'does not violate' if expected else 'violates'} the rule")
    return found


def _check_injection(skill: str, meta: dict[str, Any], body: str) -> list[LintFinding]:
    rules = [r for r in (meta.get("verification_rules") or []) if isinstance(r, dict)]
    parts = {
        "body": body,
        "name": str(meta.get("name") or ""),
        "description": str(meta.get("description") or ""),
        "triggers": "\n".join(str(t) for k in ("triggers_positive", "triggers_negative") for t in (_string_list(meta, k) or [])),
        "rule messages": "\n".join(str(r.get("message") or "") for r in rules),
    }
    found = []
    for where, text in parts.items():
        for item in sanitize(text)[1]:
            found.append(_error("injection", skill, f"{where}: {item}"))
    return found


def _check_black_hole(skill: str, meta: dict[str, Any], generic: float) -> list[LintFinding]:
    """Flag wording that claims everything: triggers without specifics, or a catch-all description."""
    phrases = sorted({m.group().lower() for m in _CATCH_ALL.finditer(str(meta.get("description") or ""))})
    if generic < 0.6 and not (generic >= 0.45 and phrases):
        return []
    detail = f"; the description is a catch-all ({', '.join(phrases)})" if phrases else ""
    return [_warning("black-hole", [skill], f"most triggers name nothing specific (genericness {generic:.2f}){detail}. "
                     "Narrow it to one job or remove it")]


def _overlaps(features: dict[str, dict]) -> list[LintFinding]:
    postings: dict[str, list[str]] = defaultdict(list)
    terms = {s: {t for trigger in f["triggers"] for t in trigger if t not in GENERIC} for s, f in features.items()}
    for skill, words in terms.items():
        for word in words:
            postings[word].append(skill)
    shared: dict[tuple[str, str], list[str]] = defaultdict(list)
    for word, skills in postings.items():
        if 1 < len(skills) <= MAX_POSTINGS:
            for i, first in enumerate(skills):
                for second in skills[i + 1 :]:
                    shared[(first, second)].append(word)
    found = []
    for (first, second), words in shared.items():
        smaller = min(len(terms[first]), len(terms[second]))
        ratio = len(words) / smaller
        if len(words) >= 2 and ratio >= OVERLAP_LIMIT:
            found.append(_warning("overlap", sorted([first, second]),
                                  f"share {len(words)} of {smaller} specific trigger words ({', '.join(sorted(words)[:6])}). "
                                  "Merge them or add negative triggers that separate them"))
    return found


def _simulate(index: Index, features: dict[str, dict], threshold: float) -> list[LintFinding]:
    """Route every skill's own triggers and see who actually wins them."""
    ids = sorted(features)
    step = max(1, -(-len(ids) // MAX_SIMULATED))
    empty = Workspace()
    stolen: dict[str, list[tuple[str, str]]] = defaultdict(list)
    unreachable = []
    for skill in ids[::step]:
        reached = False
        for terms in features[skill]["triggers"]:
            ranked = rank(Query(terms=list(terms)), index, empty)
            own = next((s.score for s in ranked if s.id == skill), 0.0)
            reached = reached or own >= threshold
            if ranked and ranked[0].id != skill and ranked[0].score > own + 1e-9:
                stolen[ranked[0].id].append((skill, " ".join(terms)))
        if not reached:
            unreachable.append(skill)
    found = []
    for winner, cases in stolen.items():
        victims = Counter(victim for victim, _ in cases)
        example_skill, example = cases[0]
        found.append(_warning("hijack", [winner, *sorted(victims)],
                              f"{winner} ranks first for {len(cases)} trigger(s) of {len(victims)} other skill(s), "
                              f'such as "{example}" from {example_skill}'))
    found += [_warning("unreachable", [s], "none of its own triggers scores above the routing threshold") for s in unreachable]
    return found


def lint_registry(registry_dir: str | Path | None = None) -> list[LintFinding]:
    """All findings, errors first. An unreadable or empty registry is itself an error."""
    config = RouterConfig.from_env()
    folder = Path(registry_dir) if registry_dir else config.registry_dir
    try:
        names = sorted(entry.name for entry in os.scandir(folder))
    except OSError:
        return [LintFinding("error", "registry", [], f"cannot read the registry folder {folder}")]
    findings: list[LintFinding] = []
    metas: dict[str, dict[str, Any]] = {}
    for name in names:
        skill, extension = os.path.splitext(name)
        if extension != ".md" or not (folder / name).is_file() or (folder / name).is_symlink():
            findings.append(_error("not-markdown", name, "only regular .md files belong in the registry"))
            continue
        if not ID_PATTERN.match(skill):
            findings.append(_error("schema", skill, "file name is not kebab-case, so the router ignores it"))
            continue
        try:
            meta, body = read_raw(folder / name)
        except (SkillFormatError, OSError) as error:
            findings.append(_error("schema", skill, str(error)))
            continue
        metas[skill] = meta
        findings += _check_schema(skill, meta, body)
        rules = meta.get("verification_rules")
        if not isinstance(rules, list):
            findings.append(_error("schema", skill, "verification_rules must be a list"))
        else:
            seen: set[str] = set()
            for rule in rules:
                findings += _check_rule(skill, rule, seen)
        findings += _check_injection(skill, meta, body)
    if not metas:
        findings.append(LintFinding("error", "registry", [], "the registry has no readable skills"))
        return findings

    index = Index.open(folder, None, time.monotonic() + 3600)  # in memory: lint never touches the hook's cache
    try:
        features: dict[str, dict] = {}
        rows = index.rowids()
        for start in range(0, len(rows), 500):
            for skill, data, _ in index.feature_rows(rows[start : start + 500]).values():
                features[skill] = data
        for skill, data in features.items():
            findings += _check_black_hole(skill, metas.get(skill, {}), data["generic"])
            if not any(t not in GENERIC for trigger in data["triggers"] for t in trigger):
                findings.append(_warning("no-specific-terms", [skill], "its triggers contain only generic words"))
        findings += _overlaps(features)
        findings += _simulate(index, features, config.threshold)
    finally:
        index.close()
    findings.sort(key=lambda f: (f.level != "error", f.code, f.skills))
    return findings
