"""Deterministic rule checks shared by the hooks, the registry tests and the benchmark.

Pure library: it knows nothing about hook state or excluded folders, so that callers can
score any file. Malformed rules are skipped; use ``rule_problem`` to report them.
"""

from __future__ import annotations

import ast
import fnmatch
import os
import re
import warnings
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_FILE_BYTES = 512 * 1024
MAX_EXCERPT = 160
REGEX_TYPES = ("regex", "regex_max", "regex_required")
_FLAGS = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL}


@dataclass(frozen=True)
class Violation:
    file: str
    line: int
    rule_id: str
    message: str
    severity: str
    excerpt: str


# --------------------------------------------------------------------------- reading


def read_source(path: str | Path) -> str | None:
    """Return the text of a file, or None if it is missing, binary or too large."""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        return None
    if len(data) > MAX_FILE_BYTES:
        return None
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):  # PowerShell 5 writes UTF-16
        return data.decode("utf-16", errors="replace")
    if b"\0" in data:
        return None
    return data.decode("utf-8-sig", errors="replace")


def _normalise(text: str) -> str:
    return text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


# --------------------------------------------------------------------------- rules


def _as_mapping(rule: Any) -> Mapping[str, Any]:
    if isinstance(rule, Mapping):
        return rule
    return vars(rule) if hasattr(rule, "__dict__") else {}


def _compile(rule: Mapping[str, Any]) -> re.Pattern[str]:
    flags = 0
    for letter in str(rule.get("flags") or ""):
        flags |= _FLAGS[letter]
    return re.compile(rule["pattern"], flags)


def rule_problem(rule: Any) -> str | None:
    """Explain why a rule cannot run, or return None if it is usable."""
    rule = _as_mapping(rule)
    if not rule.get("id"):
        return "rule has no id"
    kind = rule.get("type")
    if kind in REGEX_TYPES:
        if not isinstance(rule.get("pattern"), str):
            return "pattern is missing"
        try:
            _compile(rule)
        except KeyError as exc:
            return f"unknown regex flag {exc}"
        except (re.error, OverflowError, RecursionError) as exc:
            return f"invalid regex: {exc}"
        if kind == "regex_max" and (
            not isinstance(rule.get("max"), int) or isinstance(rule.get("max"), bool)
        ):
            return "regex_max needs an integer max"
    elif kind == "python_ast":
        if rule.get("check") not in AST_CHECKS:
            return f"unknown python_ast check {rule.get('check')!r}"
    else:
        return f"unknown rule type {kind!r}"
    return None


def rule_applies(rule: Any, path: str | Path) -> bool:
    """Match the rule's basename globs, case-insensitively on every platform."""
    globs = _as_mapping(rule).get("files") or ["*"]
    if isinstance(globs, str):
        globs = [globs]
    name = os.path.basename(str(path)).lower()
    return any(fnmatch.fnmatchcase(name, str(glob).lower()) for glob in globs)


# --------------------------------------------------------------------------- public API


def check_file(path: str | Path, rules: Iterable[Any], content: str | None = None) -> list[Violation]:
    """Check one file. With ``content`` the path is only used for its name."""
    source = _Source.of(path, rules, content)
    found = [source.violation(rule, line) for _, rule in source.rules for line in source.hits(rule)]
    found.sort(key=lambda v: v.line)
    return found


def check_files(paths: Iterable[str | Path], rules: Iterable[Any]) -> list[Violation]:
    rules = list(rules or [])
    return [violation for path in paths for violation in check_file(path, rules)]


def new_violations(path: str | Path, rules: Iterable[Any], before: str | None, after: str) -> list[Violation]:
    """Violations in ``after`` that ``before`` did not have. ``before=None`` means a new file.

    Old and new are matched by rule and line text, not line number, so moved code stays old.
    A line that was changed and still breaks a rule counts as new. See ``make_baseline``.
    """
    rules = list(rules or [])
    return violations_beyond(path, rules, make_baseline(path, rules, before), after)


def make_baseline(path: str | Path, rules: Iterable[Any], before: str | None) -> dict[str, Any]:
    """The violations of the original content, as plain JSON: rule key -> what is already there.

    regex and python_ast: {line hash: count}. regex_max: number of matches. regex_required: 1.
    None: the original could not be checked, so nothing this rule finds later is known to be new.
    """
    if before is None or not before.strip():
        return {}  # filling an empty file is like creating it
    if len(before) > MAX_FILE_BYTES:
        return unknown_baseline(path, rules)
    source = _Source.of(path, rules, before)
    baseline: dict[str, Any] = {}
    for key, rule in source.rules:
        if rule["type"] == "python_ast" and source.tree is None:
            baseline[key] = None  # e.g. a syntax error that this edit may repair
            continue
        hits = list(source.hits(rule))
        if not hits:
            continue
        if rule["type"] == "regex_max":
            baseline[key] = source.count(rule)
        elif rule["type"] == "regex_required":
            baseline[key] = 1
        else:
            counts = baseline[key] = {}
            for line in hits:
                name = source.line_key(line)
                counts[name] = counts.get(name, 0) + 1
    return baseline


def unknown_baseline(path: str | Path, rules: Iterable[Any]) -> dict[str, Any]:
    """Baseline of an original nobody could read: nothing found later is known to be new."""
    return {key: None for key, _ in _keyed(rules, path)}


def violations_beyond(
    path: str | Path, rules: Iterable[Any], baseline: Mapping[str, Any], content: str | None = None
) -> list[Violation]:
    """Like ``check_file``, without the violations recorded by ``make_baseline`` for the same rules."""
    source = _Source.of(path, rules, content)
    found: list[Violation] = []
    for key, rule in source.rules:
        old = baseline.get(key, 0)
        if old is None or (old and rule["type"] == "regex_required"):
            continue
        if old and rule["type"] == "regex_max" and source.count(rule) <= old:
            continue
        left = dict(old) if isinstance(old, Mapping) else {}
        for line in source.hits(rule):
            if left:
                name = source.line_key(line)
                if left.get(name, 0) > 0:
                    left[name] -= 1
                    continue
            found.append(source.violation(rule, line))
    found.sort(key=lambda v: v.line)
    return found


def _keyed(rules: Iterable[Any], path: str | Path) -> list[tuple[str, Mapping[str, Any]]]:
    """Usable rules for this file, each with a unique key even if two skills share a rule id."""
    seen: dict[str, int] = {}
    result = []
    for rule in rules or []:
        if not rule_applies(rule, path) or rule_problem(rule):
            continue
        rule = _as_mapping(rule)
        name = str(rule["id"])
        seen[name] = seen.get(name, 0) + 1
        result.append((name if seen[name] == 1 else f"{name}#{seen[name]}", rule))
    return result


class _Source:
    """One version of a file with the rules that apply to it."""

    def __init__(self, path: str | Path, rules: list[tuple[str, Mapping[str, Any]]], text: str):
        self.path = path
        self.rules = rules
        self.text = text
        self.lines = text.split("\n")
        self._tree: ast.AST | None = None
        self._parsed = False

    @classmethod
    def of(cls, path: str | Path, rules: Iterable[Any], content: str | None) -> "_Source":
        """``content=None`` reads the file. Unreadable or oversized content gets no rules."""
        keyed = _keyed(rules, path)
        if keyed and content is None:
            content = read_source(path)
        if content is None or len(content) > MAX_FILE_BYTES:
            return cls(path, [], "")
        return cls(path, keyed, _normalise(content))

    @property
    def tree(self) -> ast.AST | None:
        if not self._parsed:
            self._tree, self._parsed = _parse(self.path, self.text), True
        return self._tree

    def hits(self, rule: Mapping[str, Any]) -> Iterator[int]:
        if rule["type"] != "python_ast":
            found: Iterable[int] = _regex_hits(rule, self.text)
        else:
            found = AST_CHECKS[rule["check"]](self.tree, str(self.path)) if self.tree is not None else ()
        return (min(max(line, 1), len(self.lines)) for line in found)

    def count(self, rule: Mapping[str, Any]) -> int:
        return sum(1 for _ in _compile(rule).finditer(self.text))

    def line_key(self, line: int) -> str:
        """Hash of the whole line with whitespace collapsed; excerpts are cut and could collide."""
        import hashlib  # the routing hook never needs it

        text = " ".join(self.lines[line - 1].split())
        return hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()

    def violation(self, rule: Mapping[str, Any], line: int) -> Violation:
        return Violation(
            file=str(self.path),
            line=line,
            rule_id=str(rule["id"]),
            message=str(rule.get("message") or "Rule violated."),
            severity="warning" if rule.get("severity") == "warning" else "error",
            excerpt=self.lines[line - 1].strip()[:MAX_EXCERPT],
        )


def _regex_hits(rule: Mapping[str, Any], text: str) -> Iterator[int]:
    pattern = _compile(rule)
    if rule["type"] == "regex_required":
        if not pattern.search(text):
            yield 1
        return
    allowed = rule["max"] if rule["type"] == "regex_max" else 0
    line, position = 1, 0
    for count, match in enumerate(pattern.finditer(text), start=1):
        if count <= allowed:
            continue
        # A pattern may start with \s*, so report the first visible character.
        matched = match.group()
        start = match.start() + len(matched) - len(matched.lstrip())
        if start >= position:
            line += text.count("\n", position, start)
            position = start
            yield line
        else:
            yield text.count("\n", 0, start) + 1
        if rule["type"] == "regex_max":
            return


# --------------------------------------------------------------------------- python_ast


def _parse(path: str | Path, text: str) -> ast.AST | None:
    if Path(str(path)).suffix.lower() not in (".py", ".pyi", ".pyw"):
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def _aliases(tree: ast.AST) -> dict[str, str]:
    """Map local names to the dotted names they were imported from."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.asname:
                    names[item.asname] = item.name
                else:
                    root = item.name.split(".")[0]
                    names[root] = root
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for item in node.names:
                names[item.asname or item.name] = f"{node.module}.{item.name}"
    return names


def _written_name(node: ast.AST) -> str:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return ""
    parts.append(node.id)
    return ".".join(reversed(parts))


def _resolve(node: ast.AST, aliases: Mapping[str, str]) -> str:
    """Dotted name of an expression, only if its root was imported."""
    root, _, rest = _written_name(node).partition(".")
    if root not in aliases:
        return ""
    return aliases[root] + (f".{rest}" if rest else "")


def _calls(tree: ast.AST) -> Iterator[ast.Call]:
    return (node for node in ast.walk(tree) if isinstance(node, ast.Call))


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _is_none(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _bare_except(tree: ast.AST, path: str) -> Iterator[int]:
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            yield node.lineno


_MUTABLE_CALLS = {
    "list", "dict", "set", "bytearray",
    "collections.defaultdict", "collections.deque", "collections.OrderedDict", "collections.Counter",
}


def _mutable_default_arg(tree: ast.AST, path: str) -> Iterator[int]:
    aliases = _aliases(tree)
    literals = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for default in [*node.args.defaults, *node.args.kw_defaults]:
            if isinstance(default, literals):
                yield default.lineno
            elif isinstance(default, ast.Call):
                name = _resolve(default.func, aliases) or _written_name(default.func)
                if name in _MUTABLE_CALLS:
                    yield default.lineno


def _eval_or_exec(tree: ast.AST, path: str) -> Iterator[int]:
    """Only the builtins: ``model.eval()`` and ``cursor.exec()`` are fine."""
    for call in _calls(tree):
        if _written_name(call.func) in ("eval", "exec", "builtins.eval", "builtins.exec"):
            yield call.lineno


def _subprocess_shell_true(tree: ast.AST, path: str) -> Iterator[int]:
    aliases = _aliases(tree)
    for call in _calls(tree):
        shell = _keyword(call, "shell")
        if isinstance(shell, ast.Constant) and shell.value:
            if _resolve(call.func, aliases).startswith("subprocess."):
                yield call.lineno


# Upper-case keywords, or lower-case ones followed by something shaped like SQL, so that
# prose such as "Select a plan from ..." is not reported.
_SQL_COLUMNS = r"[\w.*()]+(?: +as +\w+)?(?:\s*,\s*[\w.*()]+(?: +as +\w+)?)*"
_SQL = re.compile(
    r"\A[\s(]*(?:"
    r"SELECT\b[\s\S]*?\sFROM\b|INSERT\s+(?:OR\s+\w+\s+)?INTO\b|UPDATE\s+\S+\s+SET\b|DELETE\s+FROM\b"
    r"|REPLACE\s+INTO\b|MERGE\s+INTO\b|(?:DROP|ALTER|CREATE|TRUNCATE)\s+TABLE\b|WITH\s+\w+\s+AS\s*\(|WHERE\s+\S+"
    rf"|select\s+(?:distinct\s+)?{_SQL_COLUMNS}\s+from\b|insert\s+into\s+\S+\s*(?:\(|values\b|select\b)"
    r"|update\s+\S+\s+set\s+\S+\s*=|delete\s+from\s+\S+\s+where\b"
    r")"
)
_HOLE = "x"


def _sql_template(node: ast.AST) -> tuple[str, bool] | None:
    """Return (text with holes, has dynamic parts) for a string-building expression."""
    if isinstance(node, ast.Constant):
        return (node.value, False) if isinstance(node.value, str) else (_HOLE, True)
    if isinstance(node, ast.JoinedStr):
        text, dynamic = "", False
        for part in node.values:
            if isinstance(part, ast.Constant):
                text += str(part.value)
            else:
                text += _HOLE
                dynamic = dynamic or not _is_named_constant(getattr(part, "value", part))
        return text, dynamic
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        # Iterative: long concatenations nest deeply on the left.
        parts: list[ast.AST] = []
        while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            parts.append(node.right)
            node = node.left
        parts.append(node)
        pieces = [_sql_template(part) or (_HOLE, True) for part in reversed(parts)]
        return "".join(p[0] for p in pieces), any(p[1] for p in pieces)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        left = _sql_template(node.left)
        return (left[0], True) if left else None
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
        and (node.args or node.keywords)
    ):
        base = _sql_template(node.func.value)
        return (base[0], True) if base else None
    if _is_named_constant(node):
        return _HOLE, False
    return None


def _is_named_constant(node: ast.AST) -> bool:
    """ALL_CAPS names are trusted constants, e.g. a table name that cannot be bound."""
    return isinstance(node, ast.Constant) or (
        isinstance(node, ast.Name) and node.id.isupper() and len(node.id) > 1
    )


def _sql_string_building(tree: ast.AST, path: str) -> Iterator[int]:
    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.JoinedStr, ast.BinOp, ast.Call)):
            template = _sql_template(node)
            if template and template[1] and _SQL.match(template[0]):
                yield node.lineno
                continue  # report the outermost expression once
        stack.extend(ast.iter_child_nodes(node))


_HTTP_VERBS = {"get", "post", "put", "patch", "delete", "head", "options", "request"}


def _http_call_without_timeout(tree: ast.AST, path: str) -> Iterator[int]:
    """requests and urlopen wait forever by default; httpx only with ``timeout=None``."""
    aliases = _aliases(tree)
    sessions: set[str] = set()
    for node in ast.walk(tree):
        pairs: list[tuple[ast.AST, ast.AST | None]] = []
        if isinstance(node, ast.Assign):
            pairs = [(target, node.value) for target in node.targets]
        elif isinstance(node, ast.AnnAssign):
            pairs = [(node.target, node.value)]
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            pairs = [(node.optional_vars, node.context_expr)]
        for target, value in pairs:
            if _is_requests_session(value, aliases):
                sessions.add(_written_name(target))
    sessions.discard("")

    for call in _calls(tree):
        name = _resolve(call.func, aliases)
        module, _, attr = name.rpartition(".")
        timeout = _keyword(call, "timeout")
        unbounded = timeout is None and not any(kw.arg is None for kw in call.keywords)
        if module in ("httpx", "httpx.Client", "httpx.AsyncClient"):
            if _is_none(timeout):
                yield call.lineno
            continue
        if name == "urllib.request.urlopen":
            unbounded = unbounded and len(call.args) < 3
        elif module in ("requests", "requests.api") and attr in _HTTP_VERBS:
            pass
        elif isinstance(call.func, ast.Attribute) and call.func.attr in _HTTP_VERBS:
            owner = call.func.value
            if _written_name(owner) not in sessions and not _is_requests_session(owner, aliases):
                continue
        else:
            continue
        if unbounded or _is_none(timeout):
            yield call.lineno


def _is_requests_session(node: ast.AST | None, aliases: Mapping[str, str]) -> bool:
    return isinstance(node, ast.Call) and _resolve(node.func, aliases) in (
        "requests.Session", "requests.session", "requests.sessions.Session",
    )


def _print_call(tree: ast.AST, path: str) -> Iterator[int]:
    for call in _calls(tree):
        if isinstance(call.func, ast.Name) and call.func.id == "print":
            yield call.lineno


def _assert_in_production(tree: ast.AST, path: str) -> Iterator[int]:
    file = Path(path)
    name = file.name.lower()
    if (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
        or file.parent.name.lower() in ("test", "tests")
    ):
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            yield node.lineno


def _async_blocking_sleep(tree: ast.AST, path: str) -> Iterator[int]:
    aliases = _aliases(tree)
    stack: list[tuple[ast.AST, bool]] = [(tree, False)]
    while stack:
        node, in_async = stack.pop()
        if in_async and isinstance(node, ast.Call) and _resolve(node.func, aliases) == "time.sleep":
            yield node.lineno
        if isinstance(node, ast.AsyncFunctionDef):
            in_async = True
        elif isinstance(node, (ast.FunctionDef, ast.Lambda)):
            in_async = False
        stack.extend((child, in_async) for child in ast.iter_child_nodes(node))


AST_CHECKS = {
    "bare_except": _bare_except,
    "mutable_default_arg": _mutable_default_arg,
    "eval_or_exec": _eval_or_exec,
    "subprocess_shell_true": _subprocess_shell_true,
    "sql_string_building": _sql_string_building,
    "http_call_without_timeout": _http_call_without_timeout,
    "print_call": _print_call,
    "assert_in_production": _assert_in_production,
    "async_blocking_sleep": _async_blocking_sleep,
}
