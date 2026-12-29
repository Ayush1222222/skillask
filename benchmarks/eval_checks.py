"""Evaluator 1: deterministic checks on the saved Eval B outputs. Makes no model calls.

    python benchmarks/eval_checks.py            check every finished run that is not checked yet

(a) SkillGate's own gold-skill rules, new violations only. (b) Independent checks: pinned ruff, a syntax
check per changed file, expected files, and hidden pytest tests in a copy of the workspace.
A tool that is missing, or that cannot tell a good fixture from a broken one, gives "not checked", never a pass.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
import warnings
import xml.etree.ElementTree as ET
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_common as common  # noqa: E402
from bench_arms import read_registry  # noqa: E402
from bench_proc import run_bounded  # noqa: E402

RUFF, ESBUILD, SQLGLOT, PYTEST = "ruff@0.17.8", "esbuild@0.28.2", "sqlglot==30.41.0", "pytest==9.2.0"
TEST_PYTHON = "3.12"
TEST_TIMEOUT, TOOL_TIMEOUT, INSTALL_TIMEOUT = 60, 90, 300
SQL_DIALECTS = ("postgres", "sqlite", "mysql")
RESULTS_NAME = "eval_checks_results.json"
CHECKER_VERSION = 1

_ENV_KEEP = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE", "TEMP", "TMP", "TMPDIR", "HOME",
             "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMDATA", "LANG", "LC_ALL",
             "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"}


def clean_env(home: Path | None = None, base: dict[str, str] | None = None) -> dict[str, str]:
    """An allowlist, so no API key can reach a tool or generated code. `home` also hides the user's profile."""
    env = {k: v for k, v in (os.environ if base is None else base).items() if k.upper() in _ENV_KEEP}
    env |= {"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1"}
    if home is not None:
        for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR"):
            env[name] = str(home)
    return env


def _run(cmd: list[str], cwd: Path, *, env: dict[str, str], timeout: float, logs: Path, stdin: str = ""):
    """(ProcResult or None if it could not start, stdout, stderr)."""
    logs.mkdir(parents=True, exist_ok=True)
    out, err = logs / "out.txt", logs / "err.txt"
    try:
        proc = run_bounded(cmd, cwd=cwd, env=env, stdin=stdin, stdout_path=out, stderr_path=err, timeout=timeout)
    except OSError as error:
        return None, "", str(error)
    return proc, out.read_text(encoding="utf-8", errors="replace"), err.read_text(encoding="utf-8", errors="replace")


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


# --- syntax ------------------------------------------------------------------------------------

_VOID = set("area base br col embed hr img input link meta param source track wbr".split())
_OPTIONAL_END = set("html head body p li dt dd option optgroup thead tbody tfoot tr td th colgroup caption rt rp".split())


class _Html(HTMLParser):
    """Tag balance, which browsers repair silently and html.parser accepts. Also collects inline code."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, int]] = []
        self.errors: list[str] = []
        self.inline: list[tuple[str, str]] = []  # (extension, code)
        self._code: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in _VOID:
            return
        self.stack.append((tag, self.getpos()[0]))
        attr = {k: (v or "").lower() for k, v in attrs}
        kind = attr.get("type", "")
        if tag == "script" and "src" not in attr:
            ext = ("js" if kind in ("", "module", "text/javascript", "application/javascript")
                   else "jsx" if kind == "text/babel" else None)
            self._code = (ext, []) if ext else None
        elif tag == "style" and kind in ("", "text/css"):
            self._code = ("css", [])

    def handle_startendtag(self, tag, attrs):
        inside_svg = any(t in ("svg", "math") for t, _ in self.stack)
        if tag not in _VOID and tag not in ("svg", "math") and not inside_svg:
            self.errors.append(f"line {self.getpos()[0]}: <{tag}/> does not close the element")

    def handle_data(self, data):
        if self._code is not None:
            self._code[1].append(data)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._code is not None:
            if "".join(self._code[1]).strip():
                self.inline.append((self._code[0], "".join(self._code[1])))
            self._code = None
        if tag in _VOID:
            return
        for depth in range(len(self.stack) - 1, -1, -1):
            if self.stack[depth][0] == tag:
                for name, line in self.stack[depth + 1:]:
                    if name not in _OPTIONAL_END:
                        self.errors.append(f"line {line}: <{name}> is not closed before </{tag}>")
                del self.stack[depth:]
                return
        if tag not in ("p", "br"):
            self.errors.append(f"line {self.getpos()[0]}: </{tag}> has no opening tag")


def check_html(text: str) -> tuple[list[str], list[tuple[str, str]]]:
    parser = _Html()
    parser.feed(text)
    parser.close()
    errors = parser.errors + [f"line {line}: <{name}> is never closed" for name, line in parser.stack
                              if name not in _OPTIONAL_END]
    if not re.search(r"<\w+", text):
        errors.append("contains no HTML element")
    return errors, parser.inline


_SQL_SCRIPT = f"""
import json, sys, sqlglot
from sqlglot import exp
import logging; logging.disable(logging.CRITICAL)
text, errors, unknown = sys.stdin.buffer.read().decode("utf-8"), [], False
for dialect in {SQL_DIALECTS!r}:
    try:
        trees = [t for t in sqlglot.parse(text, read=dialect) if t is not None]
    except Exception as error:
        errors.append(dialect + ": " + str(error).splitlines()[0][:160]); continue
    if trees and not any(isinstance(t, exp.Command) for t in trees):
        print(json.dumps({{"state": "ok"}})); break
    unknown = True
else:
    print(json.dumps({{"state": "not_checked", "detail": "not understood by the parser"}} if unknown
                     else {{"state": "error", "detail": "; ".join(errors)}}))
"""

_ESBUILD_LOADERS = {"js": "jsx", "jsx": "jsx", "mjs": "jsx", "cjs": "jsx", "ts": "ts", "mts": "ts", "tsx": "tsx",
                    "css": "css"}


class Tools:
    """External checkers, each proven on a good and a broken sample before its verdicts count."""

    def __init__(self, work: Path):
        self.work = work
        self.work.mkdir(parents=True, exist_ok=True)
        self.env = clean_env()
        self.uv, self.npx = shutil.which("uv"), shutil.which("npx")
        self.state: dict[str, str] = {}

    def probe(self) -> dict[str, str]:
        samples = {
            "esbuild": (lambda t: self.esbuild("tsx", t)["state"], "const a: number = <b>1</b>;\n", "const a = <b>1</i>;\n"),
            "esbuild-css": (lambda t: self.esbuild("css", t)["state"], "a { color: red }\n", "a { color red; } } b {\n"),
            "sqlglot": (lambda t: self.sqlglot(t)["state"], "SELECT a FROM t WHERE b = 1;", "SELECT FROM WHERE (a = ;"),
            "ruff": (lambda t: "error" if (self.ruff({"m.py": t}) or {}).get(("m.py", "F401")) else
                     ("ok" if self.ruff({"m.py": t}) is not None else "none"), "x = 1\n", "import os\n"),
        }
        for name, (check, good, broken) in samples.items():
            self.state[name] = "available"  # the check itself needs this
            if (check(good), check(broken)) != ("ok", "error"):
                self.state[name] = "unavailable"
        return dict(self.state)

    def esbuild(self, ext: str, text: str) -> dict:
        name = "esbuild-css" if ext == "css" else "esbuild"
        if not self.npx or self.state.get(name) != "available":
            return {"state": "not_checked", "detail": "esbuild unavailable"}
        # On stdin and in an empty folder, so no generated package.json or tsconfig is read.
        with tempfile.TemporaryDirectory(dir=self.work, ignore_cleanup_errors=True) as tmp:
            empty = Path(tmp) / "empty"
            empty.mkdir()
            proc, _, err = _run([self.npx, "--yes", ESBUILD, f"--loader={_ESBUILD_LOADERS[ext]}", "--log-level=warning",
                                 "--log-override:css-syntax-error=error", "--color=false"],
                                empty, env=self.env, timeout=TOOL_TIMEOUT, logs=Path(tmp) / "logs", stdin=text)
        if proc is None or proc.timed_out:
            return {"state": "not_checked", "detail": "esbuild did not run"}
        if proc.returncode == 0:
            return {"state": "ok"}
        found = re.findall(r"\[ERROR\] (.+)", err)
        return ({"state": "error", "detail": "; ".join(found)[:300]} if found
                else {"state": "not_checked", "detail": "esbuild failed to start"})

    def sqlglot(self, text: str) -> dict:
        if not self.uv or self.state.get("sqlglot") != "available":
            return {"state": "not_checked", "detail": "sqlglot unavailable"}
        with tempfile.TemporaryDirectory(dir=self.work, ignore_cleanup_errors=True) as tmp:
            script = Path(tmp) / "check_sql.py"
            script.write_text(_SQL_SCRIPT, encoding="utf-8")
            proc, out, _ = _run([self.uv, "run", "--no-project", "--isolated", "--with", SQLGLOT, "python", "-I", str(script)],
                                Path(tmp), env=self.env, timeout=TOOL_TIMEOUT, logs=Path(tmp) / "logs", stdin=text)
        try:
            return json.loads(out) if proc and not proc.timed_out else {"state": "not_checked", "detail": "no result"}
        except ValueError:
            return {"state": "not_checked", "detail": "sqlglot failed to start"}

    def ruff(self, files: dict[str, str]) -> Counter | None:
        """Counts by (file, code), or None if ruff did not run. Syntax errors are counted by the syntax check."""
        if not files:
            return Counter()
        if not self.uv or self.state.get("ruff") != "available":
            return None
        with tempfile.TemporaryDirectory(dir=self.work, ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve() / "src"
            _write(root, files)
            proc, out, _ = _run([self.uv, "tool", "run", RUFF, "check", "--isolated", "--no-cache", "--extend-select", "S",
                                 "--per-file-ignores", "test_*.py:S101", "--per-file-ignores", "*_test.py:S101",
                                 "--target-version", "py312", "--output-format", "json", "."],
                                root, env=self.env, timeout=TOOL_TIMEOUT, logs=Path(tmp) / "logs")
            if proc is None or proc.timed_out or proc.returncode not in (0, 1):
                return None
            try:
                rows = json.loads(out)
            except ValueError:
                return None
            return Counter((Path(r["filename"]).resolve().relative_to(root).as_posix(), r["code"]) for r in rows
                           if r.get("code") and r["code"] != "invalid-syntax")


def syntax(rel: str, text: str, tools: Tools) -> dict:
    """{"state": ok | error | not_checked, "detail"?}"""
    ext = PurePosixPath(rel).suffix.lower().lstrip(".")
    try:
        if ext == "py":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ast.parse(text)
        elif ext == "json":
            if re.match(r"(ts|js)config.*\.json$", PurePosixPath(rel).name):
                return {"state": "not_checked", "detail": "JSON with comments"}
            json.loads(text)
        elif ext in ("yaml", "yml"):
            for _ in yaml.parse(text, Loader=yaml.SafeLoader):
                pass
        elif ext == "toml":
            tomllib.loads(text)
        elif ext in ("html", "htm"):
            errors, inline = check_html(text)
            parts = [tools.esbuild(kind, code) for kind, code in inline]
            errors += [f"inline code: {p['detail']}" for p in parts if p["state"] == "error"]
            if errors:
                return {"state": "error", "detail": "; ".join(errors[:5]), "count": len(errors)}
            if any(p["state"] == "not_checked" for p in parts):
                return {"state": "not_checked", "detail": "inline script or style not checked"}
        elif ext in _ESBUILD_LOADERS:
            return tools.esbuild(ext, text)
        elif ext == "sql":
            return tools.sqlglot(text)
        else:
            return {"state": "not_checked", "detail": "no checker for this file type"}
    except (SyntaxError, ValueError, yaml.YAMLError, RecursionError) as error:
        return {"state": "error", "detail": " ".join(str(error).split())[:300]}
    return {"state": "ok"}


# --- hidden tests ------------------------------------------------------------------------------

_REQUIREMENT = re.compile(r"[A-Za-z0-9][\w.-]*(\[[\w,.-]+\])?((==|>=|<=|~=|<|>|!=)[\w.*+!]+(,(==|>=|<=|~=|<|>|!=)[\w.*+!]+)*)?")

_LAUNCHER = """
import os, sys
ws, junit, ini, *tests = sys.argv[1:]
import pytest
os.chdir(ws)
sys.path.insert(0, ws)
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", "-c", ini, "--rootdir", ws, "--junitxml", junit, *tests]))
"""


class TestEnvs:
    """One virtual environment per `requires` set. The resolved versions are kept in the results and reused."""

    def __init__(self, root: Path, pins: dict[str, list[str]] | None = None):
        self.root, self.pins, self.uv = root, dict(pins or {}), shutil.which("uv")
        self.ready: dict[str, tuple[Path | None, str]] = {}

    def get(self, requires: list[str]) -> tuple[str, Path | None, str]:
        """(key, interpreter or None, problem)."""
        wanted = sorted({r.strip() for r in requires})
        key = " ".join(wanted) or "(none)"
        if key not in self.ready:
            self.ready[key] = self._build(key, wanted)
        return key, *self.ready[key]

    def _build(self, key: str, wanted: list[str]) -> tuple[Path | None, str]:
        bad = [r for r in wanted if not _REQUIREMENT.fullmatch(r.replace(" ", ""))]
        if bad:
            return None, f"not a plain requirement: {bad[0][:60]}"
        if not self.uv:
            return None, "uv unavailable"
        install = self.pins.get(key) or [PYTEST, *(r.replace(" ", "") for r in wanted if not re.match(r"pytest\b(?!-)", r))]
        folder = self.root / hashlib.sha256("\n".join(install).encode()).hexdigest()[:12]
        python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        logs, env = self.root / "logs", clean_env()
        self.root.mkdir(parents=True, exist_ok=True)
        if not (folder / "ready").exists():
            shutil.rmtree(folder, ignore_errors=True)
            for cmd in ([self.uv, "venv", "--no-project", "--python", TEST_PYTHON, str(folder)],
                        # Wheels only: a source build would run setup code from the package.
                        [self.uv, "pip", "install", "--python", str(python), "--only-binary", ":all:", *install]):
                proc, _, err = _run(cmd, self.root, env=env, timeout=INSTALL_TIMEOUT, logs=logs)
                if proc is None or proc.timed_out or proc.returncode:
                    return None, "environment failed: " + " ".join(err.split())[-200:]
            (folder / "ready").write_text("ok", encoding="utf-8")
        proc, out, _ = _run([self.uv, "pip", "freeze", "--python", str(python)], self.root, env=env, timeout=60, logs=logs)
        if proc is None or proc.returncode or not out.strip():
            return None, "could not list the installed versions"
        self.pins[key] = out.split()
        return python, ""


def count_tests(tests: dict[str, str]) -> int:
    """Test functions in the source: the denominator when nothing could be collected."""
    total = 0
    for rel, text in tests.items():
        if PurePosixPath(rel).name.startswith("test_") or rel.endswith("_test.py"):
            try:
                total += sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")
                             for n in ast.walk(ast.parse(text)))
            except SyntaxError:
                pass
    return max(total, 1)


def run_tests(task: dict, files: dict[str, str], envs: TestEnvs, *, timeout: float = TEST_TIMEOUT) -> dict:
    tests = task.get("tests") or {}
    if not tests:
        return {"state": "not_applicable"}
    key, python, problem = envs.get(task.get("requires") or [])
    if python is None:
        return {"state": "not_checked", "detail": problem, "environment": key}
    floor = count_tests(tests)
    with tempfile.TemporaryDirectory(prefix="sgtests-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp).resolve()
        ws, home, logs = root / "project", root / "home", root / "logs"
        home.mkdir()
        ws.mkdir()
        # A conftest written by the agent could change what the hidden tests do. The pytest config is ours too.
        _write(ws, {r: t for r, t in {**task.get("seeds", {}), **files}.items()
                    if PurePosixPath(r).name != "conftest.py" or r in task.get("seeds", {})})
        _write(ws, tests)
        launcher, ini, junit = root / "launch.py", root / "empty.ini", root / "junit.xml"
        launcher.write_text(_LAUNCHER, encoding="utf-8")
        ini.write_text("[pytest]\n", encoding="utf-8")
        targets = [r for r in tests if PurePosixPath(r).name.startswith("test_") or r.endswith("_test.py")]
        # The launcher sits outside the workspace, so a generated pytest.py cannot shadow pytest.
        proc, out, err = _run([str(python), str(launcher), str(ws), str(junit), str(ini), *(targets or list(tests))],
                              root, env=clean_env(home), timeout=timeout, logs=logs)
        record: dict = {"environment": key, "passed": 0, "total": floor, "passed_ids": [], "failed_ids": []}
        if proc is None or proc.timed_out:
            return {"state": "timeout" if proc else "not_checked", **record}
        missing = sorted(set(re.findall(r"ModuleNotFoundError: No module named '([\w.]+)'", out + err)))
        if missing:
            record["missing_modules"] = missing
        try:
            cases = list(ET.parse(junit).getroot().iter("testcase"))
        except (OSError, ET.ParseError):
            return {"state": "crashed", **record, "detail": f"no test report (exit {proc.returncode})"}
        for case in cases:
            name = f"{case.get('classname')}::{case.get('name')}".strip(":")
            tags = {child.tag for child in case}
            if "skipped" in tags:
                record["skipped"] = record.get("skipped", 0) + 1
            elif tags & {"failure", "error"}:
                record["failed_ids"].append(name)
            else:
                record["passed_ids"].append(name)
        record["passed_ids"] = [n for n in record["passed_ids"] if n not in record["failed_ids"]]
        record["failed_ids"] = sorted(set(record["failed_ids"]))
        record["passed"] = len(record["passed_ids"])
        ran = record["passed"] + len(record["failed_ids"])
        # A file that fails to import is one error in the report, not all the tests it holds.
        collected = proc.returncode in (0, 1) and ran > 0
        record["total"] = ran if collected else max(floor, ran)
        return {"state": "ran" if collected else "collection_failed", **record}


# --- one run -----------------------------------------------------------------------------------

def rule_violations(task: dict, files: dict[str, str], skills: dict) -> dict:
    """The gold skills' rules on changed files. Only violations that the seed did not already have."""
    if not task["gold"]:
        return {"state": "not_applicable"}
    if not files:
        return {"state": "no_output"}
    try:
        from skillgate.verifier import new_violations, rule_applies
    except ImportError as error:
        return {"state": "not_checked", "detail": str(error)}
    rules = [r for g in task["gold"] for r in skills[g].rules]
    covered = [f for f in files if any(rule_applies(r, f) for r in rules)]
    if not covered:
        return {"state": "not_covered"}
    items = [{"file": rel, "line": v.line, "rule": v.rule_id, "severity": v.severity}
             for rel in covered for v in new_violations(rel, rules, task.get("seeds", {}).get(rel), files[rel])]
    errors = sum(i["severity"] == "error" for i in items)
    return {"state": "scored", "files": len(covered), "errors": errors, "warnings": len(items) - errors, "items": items}


def check_run(task: dict, output: dict, skills: dict, tools: Tools, envs: TestEnvs) -> dict:
    files, seeds = output["files"], task.get("seeds") or {}
    syn = {rel: syntax(rel, text, tools) for rel, text in files.items()}
    python = {r: t for r, t in files.items() if r.endswith(".py")}
    after = tools.ruff(python)
    before = tools.ruff({r: seeds[r] for r in python if r in seeds})
    if not python:
        lint: dict = {"state": "not_applicable"}
    elif after is None or before is None:
        lint = {"state": "not_checked"}
    else:
        new = after - before
        lint = {"state": "scored", "new": sum(new.values()),
                "security": sum(n for (_, code), n in new.items() if re.match(r"S\d", code)),
                "items": [{"file": f, "code": c, "count": n} for (f, c), n in sorted(new.items())]}
    present = set(files) | set(seeds)
    return {
        "rules": rule_violations(task, files, skills), "ruff": lint, "syntax": syn,
        "syntax_errors": sum(s["state"] == "error" for s in syn.values()),
        "syntax_not_checked": sum(s["state"] == "not_checked" for s in syn.values()),
        "expected_missing": [f for f in task.get("expect_files") or [] if f not in present],
        "tests": run_tests(task, files, envs),
    }


def fingerprint(task: dict, output: dict, skills: dict, state: dict) -> str:
    rules = [skills[g].rules for g in task["gold"]]
    blob = json.dumps([CHECKER_VERSION, RUFF, ESBUILD, SQLGLOT, PYTEST, state, rules, output["files"],
                       {k: task.get(k) for k in ("seeds", "tests", "requires", "expect_files", "gold")}],
                      sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def check_all(results: dict, outputs: dict, out: Path, work: Path, *, registry: Path = common.REGISTRY) -> dict:
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    skills = {s.id: s for s in read_registry(registry)}
    tools, envs = Tools(work / "tools"), TestEnvs(work / "test_envs", old.get("environments"))
    state = tools.probe()
    data = {"meta": {"fixture": results["meta"].get("fixture", False), "tools": state,
                     "versions": {"ruff": RUFF, "esbuild": ESBUILD, "sqlglot": SQLGLOT, "pytest": PYTEST,
                                  "test_python": TEST_PYTHON}, "test_timeout_s": TEST_TIMEOUT},
            "environments": envs.pins, "runs": {}}
    for record in results["runs"]:
        if record["status"] != "ok":
            continue  # reported as an outcome, never scored as clean
        key = record["key"]
        task, output = outputs["tasks"][record["task"]], outputs["runs"][key]
        digest = fingerprint(task, output, skills, state)
        kept = (old.get("runs") or {}).get(key)
        if kept and kept["fingerprint"] == digest:
            data["runs"][key] = kept
            continue
        checked = check_run(task, output, skills, tools, envs)
        data["runs"][key] = {"fingerprint": digest, **checked}
        tests = checked["tests"]
        print(f"  {key}: rules {checked['rules'].get('errors', checked['rules']['state'])}, "
              f"ruff {checked['ruff'].get('new', checked['ruff']['state'])}, syntax errors {checked['syntax_errors']}, "
              f"tests {tests['state']} {tests.get('passed', '-')}/{tests.get('total', '-')}", flush=True)
        common.write_json_atomic(out, data)
    common.write_json_atomic(out, data)
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=common.BENCH)
    args = parser.parse_args(argv)
    from eval_e2e import OUTPUTS_NAME, RESULTS_NAME as E2E_NAME, guard

    try:
        results = json.loads((args.out_dir / E2E_NAME).read_text(encoding="utf-8"))
        outputs = json.loads((args.out_dir / OUTPUTS_NAME).read_text(encoding="utf-8"))
        guard(results["meta"], args.out_dir)
    except (OSError, ValueError, common.FreezeError) as error:
        print(error, file=sys.stderr)
        return 1
    data = check_all(results, outputs, args.out_dir / RESULTS_NAME, common.RUNS)
    for name, value in data["meta"]["tools"].items():
        if value != "available":
            print(f"WARNING: {name} is unavailable; its files are reported as not checked", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
