---
id: regex-safety
name: Regex Safety
description: Write and review regular expressions that are correct and resistant to catastrophic backtracking. Use when validating or extracting text with patterns, or when a regex hangs.
kind: skill
triggers_positive:
  - write a regular expression to extract these values
  - this pattern hangs on long input
  - is this email validation regex safe
  - why does my regex match too much
  - protect against ReDoS in input validation
  - explain what this pattern does
  - match log lines and capture the fields
triggers_negative:
  - Do NOT route here if the data is JSON, HTML or CSV that needs a real parser for a pipeline (that is data pipeline quality).
  - Do NOT route here if the pattern is a shell glob inside a script (that is Bash script safety).
  - Do NOT route here if the concern is general endpoint security (that is API hardening).
file_signals: []
verification_rules:
  - id: nested-quantifier
    type: regex
    pattern: |-
      (?:re\.(?:compile|match|search|fullmatch|findall|sub)\(\s*r?["']|new RegExp\(\s*["'])[^\n]{0,200}?\((?:\?:)?(?:\\[wds]|\.|\[[^\]\n]{1,30}\])[+*]\)[+*]
    files: ["*.py", "*.ts", "*.js"]
    message: Nested quantifier can backtrack exponentially. Make the repetition unambiguous.
    severity: error
    bad_example: 're.compile(r"^(\w+)*$")'
    good_example: 're.compile(r"^\w+(?:-\w+)*$")'
  - id: unanchored-validation
    type: regex
    pattern: |-
      \bre\.match\([^\n]{0,120}\)\s*(?:is not None|!= None)
    files: ["*.py"]
    message: re.match only anchors the start. Use re.fullmatch for validation.
    severity: warning
    bad_example: 'return re.match(r"\d+", s) is not None'
    good_example: 'return re.fullmatch(r"\d+", s) is not None'
---
# Regex Safety

First ask whether a regex is the right tool. Use a parser for nested or quoted formats (HTML, JSON, CSV, URLs, email addresses beyond a rough shape).

## Writing
- State what must match and what must not, with examples of both, before writing the pattern.
- Validation uses a full match; extraction uses boundaries so it does not grab partial tokens.
- Prefer a negated class (`[^,\n]*`) to a lazy dot.
- Use named groups and verbose mode for anything long.
- Be explicit about case, multiline and dot-all flags, and about Unicode: `\d` and `\w` match more than ASCII.

## Backtracking
The danger is ambiguity: a repeated group whose body can split the same text several ways, alternatives that overlap inside a repeat, or adjacent repeats of the same class. Rewrite so each character has one possible owner, use atomic groups or possessive quantifiers where available, and bound repetition. For untrusted patterns or inputs, use a linear-time engine such as RE2 and cap input length before matching.

## Verify
Test positives, negatives, empty input, very long input and a near-miss designed to force backtracking (many repeats followed by one wrong character). Time it at two sizes; if doubling the input much more than doubles the time, fix it. Explain the final pattern piece by piece.

## Common traps
- `$` also matching before a trailing newline; use a full match.
- An unescaped dot matching any character in domains or file names.
- A character class range such as `[A-z]` that includes punctuation.
- Flags passed in the count position of `re.sub`.
