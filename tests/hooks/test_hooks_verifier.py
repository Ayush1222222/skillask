import pytest

from skillgate.verifier import check_file, check_files, rule_problem


def regex(pattern, kind="regex", **extra):
    return {"id": "r", "type": kind, "pattern": pattern, "message": "m", "severity": "error", **extra}


def lines(rule, content, name="a.txt"):
    return [v.line for v in check_file(name, [rule], content)]


def ast_lines(check, content, name="app.py"):
    return lines({"id": "r", "type": "python_ast", "check": check, "files": ["*.py"]}, content, name)


def test_regex_types_and_line_numbers():
    assert lines(regex("foo"), "foo\r\n\r\nx foo foo\rfoo") == [1, 3, 3, 4]
    assert lines(regex(r"\s*foo"), "a\n\n\nfoo") == [4]
    assert lines(regex("foo"), "a\f\u2028b\nfoo") == [2]
    assert lines(regex("^foo$", flags="im"), "x\r\nFOO\r\n") == [2]
    assert lines(regex("a.b", flags="s"), "a\nb") == [1]
    assert lines(regex("foo", "regex_max", max=2), "foo\nfoo\nfoo\nfoo") == [3]
    assert lines(regex("foo", "regex_max", max=4), "foo\nfoo") == []
    assert lines(regex("foo", "regex_required"), "bar") == [1]
    assert lines(regex("foo", "regex_required"), "a foo") == []


def test_violation_fields_and_globs():
    (violation,) = check_file("X/Page.TSX", [regex("foo", files=["*.tsx"], severity="warning")], "\n  foo()  ")
    assert (violation.line, violation.rule_id, violation.severity, violation.excerpt) == (2, "r", "warning", "foo()")
    assert check_file("page.css", [regex("foo", files=["*.tsx"])], "foo") == []


def test_files_on_disk(tmp_path):
    (tmp_path / "utf16.txt").write_bytes("foo".encode("utf-16"))
    (tmp_path / "bom.txt").write_bytes(b"\xef\xbb\xbffoo")
    (tmp_path / "bin.txt").write_bytes(b"foo\0")
    (tmp_path / "latin.txt").write_bytes(b"\xe9 foo")
    names = ["utf16.txt", "bom.txt", "bin.txt", "latin.txt", "missing.txt"]
    found = check_files([tmp_path / n for n in names], [regex("^foo| foo")])
    assert [v.file[-9:] for v in found] == ["utf16.txt", str(tmp_path / "bom.txt")[-9:], "latin.txt"]


def test_bad_rules_are_skipped_but_reported():
    bad = [regex("("), regex("x", flags="q"), regex("x", "regex_max"), {"id": "a", "type": "python_ast", "check": "?"},
           {"id": "b", "type": "?"}, {"type": "regex", "pattern": "x"}]
    assert all(rule_problem(rule) for rule in bad)
    assert [v.line for v in check_file("a.py", [*bad, regex("x")], "x")] == [1]


def test_syntax_error_still_runs_regex_rules():
    rules = [{"id": "p", "type": "python_ast", "check": "print_call"}, regex("print")]
    assert [v.rule_id for v in check_file("a.py", rules, "print(1)\ndef (")] == ["r"]


CASES = [
    ("bare_except", "try:\n  x\nexcept:\n  pass\ntry:\n  x\nexcept Exception:\n  pass", [3]),
    ("mutable_default_arg", "def f(a, b=[], *, c={}): pass\nasync def g(a=None, b=()): pass\nh = lambda x=set(): x", [1, 1, 3]),
    ("mutable_default_arg", "from collections import defaultdict as dd\ndef f(a=dd(list)): pass", [2]),
    ("eval_or_exec", "eval('1')\nmodel.eval()\nexec(x)\nast.literal_eval(x)", [1, 3]),
    ("subprocess_shell_true", "import subprocess as sp\nfrom subprocess import run\nsp.Popen(x, shell=True)\nrun(x, shell=True)\nrun(x, shell=False)\nother(shell=True)", [3, 4]),
    ("print_call", "print(1)\nlog.print(1)", [1]),
    ("async_blocking_sleep", "import time, asyncio\nfrom time import sleep as zz\nasync def f():\n  time.sleep(1)\n  zz(1)\n  await asyncio.sleep(1)\n  def g():\n    time.sleep(1)\ndef h():\n  time.sleep(1)", [4, 5]),
    ("http_call_without_timeout", "import requests as r, httpx\nfrom urllib.request import urlopen\nr.get(u)\nr.get(u, timeout=5)\nr.post(u, timeout=None)\nurlopen(u)\nurlopen(u, None, 5)\nhttpx.get(u)\nhttpx.get(u, timeout=None)\nr.get(u, **kw)\nd.get('k')", [3, 5, 6, 9]),
    ("http_call_without_timeout", "import requests\ns = requests.Session()\ns.get(u)\nwith requests.Session() as t:\n  t.post(u)\n  t.post(u, timeout=1)\ncache.get(u)", [3, 5]),
]


@pytest.mark.parametrize("check, code, expected", CASES)
def test_ast_checks(check, code, expected):
    assert sorted(ast_lines(check, code)) == expected
    assert sorted(ast_lines(check, code.replace("\n", "\r\n"))) == expected


@pytest.mark.parametrize("code", [
    'q = f"SELECT * FROM users WHERE id = {uid}"',
    'q = "SELECT * FROM users WHERE id = " + uid',
    'q = "SELECT a " + "FROM t WHERE id = " + str(uid) + ";"',
    'q = "SELECT * FROM users WHERE id = %s" % uid',
    'q = "DELETE FROM users WHERE id = {}".format(uid)',
    'db.execute(f"""\n  UPDATE users SET name = \'{name}\'""")',
    'q = f"INSERT INTO {table} VALUES (1)"',
    'q = f"select id, name from users where id = {uid}"',
    'q += f" WHERE name = \'{name}\'"',
])
def test_sql_building_is_found_once(code):
    assert ast_lines("sql_string_building", code) == [1]


@pytest.mark.parametrize("code", [
    'db.execute("SELECT * FROM users WHERE id = %s", (uid,))',
    'q = "SELECT * " + "FROM users"',
    'q = f"SELECT * FROM {TABLE} WHERE id = ?"',
    'print(f"Select a plan from {name}")',
    'print("Please select one from " + name)',
    'print(f"select a plan from {name}")',
    'log.info("updated %s" % name)',
])
def test_sql_building_false_positives(code):
    assert ast_lines("sql_string_building", code) == []


def test_asserts_are_allowed_in_tests():
    assert ast_lines("assert_in_production", "assert x") == [1]
    for name in ("test_app.py", "app_test.py", "conftest.py", "tests/helpers.py"):
        assert ast_lines("assert_in_production", "assert x", name) == []
