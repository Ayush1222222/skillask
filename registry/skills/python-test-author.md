---
id: python-test-author
name: Python Test Author
description: Write focused pytest tests for Python code, including fixtures, parametrization, fakes and regression tests. Use when Python behaviour needs test coverage or a bug needs a reproducing test.
kind: skill
triggers_positive:
  - write pytest tests for this module
  - add coverage for the edge cases
  - reproduce this bug with a failing test
  - our tests are flaky, make them deterministic
  - mock the external service in these unit tests
  - parametrize these repetitive test cases
  - what should we test in this function
triggers_negative:
  - Do NOT route here if the task is restructuring code without changing behaviour (that is Python refactoring).
  - Do NOT route here if the request is setting up the CI workflow that runs tests (that is GitHub Actions work).
  - Do NOT route here if the tests are for JavaScript or TypeScript code.
file_signals: ["test_*.py", "*_test.py", "conftest.py", "pytest.ini", "pyproject.toml"]
verification_rules:
  - id: assert-true-placeholder
    type: regex
    flags: m
    pattern: |-
      ^[ \t]*assert\s+(?:True|1\s*==\s*1)[ \t]*(?:#.*)?$
    files: ["test_*.py", "*_test.py"]
    message: Assertion that cannot fail. Assert on the behaviour under test.
    severity: error
    bad_example: '    assert True'
    good_example: '    assert total(cart) == 30'
  - id: sleep-in-test
    type: regex
    pattern: |-
      \btime\.sleep\(
    files: ["test_*.py", "*_test.py"]
    message: Sleeping makes tests slow and flaky. Inject a clock or wait on a condition.
    severity: warning
    bad_example: 'time.sleep(2)'
    good_example: 'clock.advance(2)'
  - id: broad-raises
    type: regex
    pattern: |-
      \bpytest\.raises\(\s*(?:Exception|BaseException)\s*\)
    files: ["test_*.py", "*_test.py"]
    message: Catching any exception passes for the wrong reason. Name the type and use match=.
    severity: warning
    bad_example: 'with pytest.raises(Exception):'
    good_example: 'with pytest.raises(ValueError, match="negative"):'
  - id: test-mutable-default
    type: python_ast
    check: mutable_default_arg
    files: ["test_*.py", "conftest.py"]
    message: Mutable default shares state between calls. Use a fixture.
    severity: warning
    bad_example: |-
      def make(items=[]):
          return items
    good_example: |-
      def make(items=None):
          return list(items or [])
---
# Python Test Author

A test is a claim about behaviour. It should fail when the behaviour breaks and survive an internal rewrite.

## Before writing
Read the code and its callers, run the existing tests, and follow the project's layout, fixtures and naming. List the behaviours worth protecting: the normal path, boundaries (empty, one, many, maximum), invalid input, failures of dependencies and any past bug.

## Shape
- One behaviour per test, named as a sentence: `test_refund_rejects_amount_above_charge`.
- Arrange, act, assert with visible literal values. Do not recompute the expected result with the code's own logic.
- Use `pytest.mark.parametrize` for tables of inputs, with ids that read well.
- Fixtures provide setup; keep them small, and prefer factory fixtures over one giant shared object.
- Use `tmp_path`, `monkeypatch` and `capsys` instead of hand-rolled cleanup.

## Doubles
Fake at the boundary you own (the gateway class, the clock), not deep library internals. Prefer a small in-memory fake to long chains of mocks. If you patch, patch where the name is looked up and use `autospec` so wrong signatures fail.

## Determinism
No real network, no wall-clock waits, seeded randomness, no dependence on test order or shared files.

## Verify the test
Run it and confirm it passes. For a regression test, confirm it fails without the fix. For new tests on existing code, break the code briefly and check the test notices. Report the command and its real output, including anything skipped.
