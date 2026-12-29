"""Standalone checks for registry/skills (PyYAML + re only). Schema: docs/CONTRACT.md."""
import re
from fnmatch import fnmatch
from pathlib import Path

import pytest
import yaml

REGISTRY = Path(__file__).resolve().parents[1] / "registry"
SKILLS = REGISTRY / "skills"

REQUIRED = {"id", "name", "description", "kind", "triggers_positive",
            "triggers_negative", "file_signals", "verification_rules"}
NAMED = {"frontend-deslop", "backend-api-hardening", "sql-query-optimizer",
         "landing-copy-deslop", "react-perf-audit"}
DISTRACTORS = {"web-helper", "code-assistant", "css-helper"}
TYPES = {"regex", "regex_max", "regex_required", "python_ast"}
AST_CHECKS = {"bare_except", "mutable_default_arg", "eval_or_exec",
              "subprocess_shell_true", "sql_string_building",
              "http_call_without_timeout", "print_call",
              "assert_in_production", "async_blocking_sleep"}
FLAGS = {"i": re.I, "m": re.M, "s": re.S}


def load(path):
    text = path.read_text(encoding="utf-8")
    match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z", text, re.S)
    assert match, f"{path.name}: missing frontmatter"
    meta = yaml.safe_load(match.group(1))
    meta["_body"] = match.group(2).strip()
    meta["_stem"] = path.stem
    return meta


PATHS = sorted(SKILLS.glob("*.md"))


def compile_rule(rule):
    flags = 0
    for letter in rule.get("flags", ""):
        flags |= FLAGS[letter]
    return re.compile(rule["pattern"], flags)


def violates(rule, content):
    pattern = compile_rule(rule)
    if rule["type"] == "regex":
        return pattern.search(content) is not None
    if rule["type"] == "regex_max":
        return sum(1 for _ in pattern.finditer(content)) > rule["max"]
    return pattern.search(content) is None  # regex_required


def rule_cases():
    for path in PATHS:
        for rule in load(path)["verification_rules"]:
            if rule["type"] != "python_ast":
                yield pytest.param(rule, id=f"{path.stem}:{rule['id']}")


def test_counts_and_required_skills():
    skills = [load(p) for p in PATHS]
    assert len(skills) == 31
    assert sum(s["kind"] == "skill" for s in skills) == 23
    assert sum(s["kind"] == "distractor" for s in skills) == 8
    by_id = {s["id"]: s for s in skills}
    assert len(by_id) == 31
    assert all(by_id[i]["kind"] == "skill" for i in NAMED)
    assert all(by_id[i]["kind"] == "distractor" for i in DISTRACTORS)


def test_registry_holds_only_markdown():
    assert [p for p in REGISTRY.rglob("*") if p.is_file() and p.suffix != ".md"] == []


@pytest.mark.parametrize("path", PATHS, ids=lambda p: p.stem)
def test_skill_schema(path):
    skill = load(path)
    assert REQUIRED <= set(skill)
    assert skill["id"] == skill["_stem"]
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", skill["id"])
    assert skill["name"] and skill["description"]
    assert skill["kind"] in {"skill", "distractor"}
    assert 6 <= len(skill["triggers_positive"]) <= 12
    assert 2 <= len(skill["triggers_negative"]) <= 6
    assert all(t.startswith("Do NOT route here if") for t in skill["triggers_negative"])
    assert all(isinstance(t, str) for t in skill["triggers_positive"] + skill["file_signals"])
    assert 1500 <= len(skill["_body"]) <= 6000, len(skill["_body"])

    rules = skill["verification_rules"]
    if skill["kind"] == "skill":
        assert rules
    ids = [r["id"] for r in rules]
    assert len(ids) == len(set(ids))
    for rule in rules:
        assert rule["type"] in TYPES
        assert rule["severity"] in {"error", "warning"}
        assert set(rule.get("flags", "")) <= set(FLAGS)
        assert rule["files"] and rule["message"]
        assert rule["bad_example"] and rule["good_example"]
        if rule["type"] == "python_ast":
            assert rule["check"] in AST_CHECKS
        else:
            compile_rule(rule)
        if rule["type"] == "regex_max":
            assert isinstance(rule["max"], int)


@pytest.mark.parametrize("rule", list(rule_cases()))
def test_rule_examples(rule):
    assert violates(rule, rule["bad_example"]), "bad_example did not fire"
    assert not violates(rule, rule["good_example"]), "good_example fired"


@pytest.mark.parametrize("path", PATHS, ids=lambda p: p.stem)
def test_good_examples_clear_sibling_error_rules(path):
    """A fix suggested by one rule must not be blocked by another rule."""
    rules = load(path)["verification_rules"]
    blocking = [r for r in rules if r["severity"] == "error"
                and r["type"] in {"regex", "regex_max"}]
    for source in rules:
        for other in blocking:
            shared = any(fnmatch(a, b) or fnmatch(b, a)
                         for a in source["files"] for b in other["files"])
            if other is not source and shared:
                assert not violates(other, source["good_example"]), (
                    f"good_example of {source['id']} trips {other['id']}")
