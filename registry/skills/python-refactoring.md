---
id: python-refactoring
name: Python Refactoring
description: Restructure Python code for readability and maintainability without changing behaviour, in small verified steps. Use for long functions, duplication, tangled modules and type hints.
kind: skill
triggers_positive:
  - refactor this long Python function
  - remove the duplicated logic across these modules
  - this module is a mess, restructure it
  - break the god class into smaller pieces
  - add type hints and clean up
  - untangle the circular imports
  - make this code easier to read without changing behavior
triggers_negative:
  - Do NOT route here if behaviour must change to fix an async concurrency bug (that is async correctness).
  - Do NOT route here if the only goal is new tests (that is test authoring).
  - Do NOT route here if the code is not Python.
file_signals: ["*.py", "pyproject.toml", "setup.py"]
verification_rules:
  - id: mutable-default
    type: python_ast
    check: mutable_default_arg
    files: ["*.py"]
    message: Mutable default argument is shared between calls. Default to None.
    severity: error
    bad_example: |-
      def add(x, acc=[]):
          acc.append(x)
    good_example: |-
      def add(x, acc=None):
          acc = [] if acc is None else acc
  - id: eval-exec
    type: python_ast
    check: eval_or_exec
    files: ["*.py"]
    message: eval and exec run arbitrary code. Use a lookup table or ast.literal_eval.
    severity: error
    bad_example: 'value = eval(text)'
    good_example: 'value = ast.literal_eval(text)'
  - id: star-import
    type: regex
    flags: m
    pattern: |-
      ^from[ \t]+[\w.]+[ \t]+import[ \t]+\*
    files: ["*.py"]
    message: Star import hides where names come from. Import them explicitly.
    severity: warning
    bad_example: 'from os.path import *'
    good_example: 'from os.path import join'
  - id: type-equality
    type: regex
    pattern: |-
      \btype\([^()\n]{1,60}\)\s*(?:==|!=)
    files: ["*.py"]
    message: Comparing types rejects subclasses. Use isinstance.
    severity: warning
    bad_example: 'if type(x) == dict:'
    good_example: 'if isinstance(x, dict):'
---
# Python Refactoring

Refactoring changes structure, never behaviour. If you find a bug, report it and fix it separately.

## Safety net
Run the tests and linter first and record the baseline. Where coverage is thin, add characterisation tests that pin current outputs, including odd ones. Find all callers, including string references, entry points and reflection, before renaming or moving.

## Steps
Make one mechanical change at a time and run the tests after each: rename, extract function, move, inline, replace condition with a dictionary or early return.

## What is worth doing
- Separate pure logic from input and output so it can be tested directly.
- Extract by meaning; a function name should save the reader from its body.
- Replace parallel lists and loose dictionaries with dataclasses.
- Remove duplication only when the copies must change together.
- Break import cycles by moving shared types down, not by importing inside functions.
- Delete dead code; version control remembers it.

## What to avoid
New abstraction layers for one caller, mass reformatting mixed with logic, and silent changes to public signatures or exception types.

## Verify
Tests, type checker and linter at least as good as the baseline. Summarise what moved where, what stayed deliberately, and any behaviour question you noticed.

## Common traps
- Renaming a symbol that configuration or templates refer to by string.
- Changing the order of import side effects.
- Turning a generator into a list, which changes memory use and timing.
- Narrowing a caught exception while moving code.
