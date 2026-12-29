---
id: cli-tool-design
name: CLI Tool Design
description: Design command-line tools with predictable arguments, exit codes, stdout and stderr use, and helpful errors. Use when building or improving a terminal program or subcommand.
kind: skill
triggers_positive:
  - build a command line tool for this
  - add a subcommand with flags
  - make the output pipeable as JSON
  - the tool returns zero even when it fails
  - improve the help text of our CLI
  - add a dry run option
  - parse arguments with argparse
triggers_negative:
  - Do NOT route here if the deliverable is a short shell script (that is Bash script safety).
  - Do NOT route here if the interface is a web page (that is frontend UI work).
  - Do NOT route here if the task is HTTP API endpoints (that is API hardening).
file_signals: ["pyproject.toml", "cli.py", "__main__.py", "Cargo.toml", "bin/*"]
verification_rules:
  - id: manual-argv
    type: regex
    pattern: |-
      \bsys\.argv\[\s*[1-9]
    files: ["*.py"]
    message: Hand-indexed argv gives no help or validation. Use argparse or the project's CLI library.
    severity: warning
    bad_example: 'path = sys.argv[1]'
    good_example: 'args = parser.parse_args(argv)'
  - id: shell-true
    type: python_ast
    check: subprocess_shell_true
    files: ["*.py"]
    message: shell=True invites injection and quoting bugs. Pass an argument list.
    severity: error
    bad_example: |-
      import subprocess
      subprocess.run(f"rm {name}", shell=True)
    good_example: |-
      import subprocess
      subprocess.run(["rm", "--", name], check=True)
  - id: error-exit-zero
    type: regex
    pattern: |-
      \bprint\(\s*f?["'](?:Error|ERROR)\b[^\n]{0,200}\n[ \t]*(?:sys\.exit\(\s*0?\s*\)|return\s+0\b)
    files: ["*.py"]
    message: Failure reported with exit status 0. Write to stderr and exit non-zero.
    severity: warning
    bad_example: |-
      print("Error: no file")
      sys.exit(0)
    good_example: |-
      print("Error: no file", file=sys.stderr)
      sys.exit(2)
---
# CLI Tool Design

A command-line tool is an interface for people and scripts at once. Behave the way the other tools in the pipe expect.

## Arguments
Use a parsing library. Verbs as subcommands, nouns as positionals, options with long names and only common short ones. Support `--help`, `--version` and `--` to end options. Show one realistic example in help. Precedence is flag, then environment, then config file, then default.

## Streams and status
- Results go to stdout; progress, warnings and errors go to stderr.
- Exit 0 on success, non-zero on failure, 2 for usage errors. Document any special codes.
- Offer `--json` with a stable shape for scripts.
- Colour and spinners only when attached to a terminal, and respect `NO_COLOR`.

## Errors
Say what failed, on which input, and what to try. No traceback for expected problems; keep it behind a verbose flag.

## Safety
Destructive commands show what they will affect, support `--dry-run`, and require a confirmation or `--yes`. Writes are atomic: write a temporary file, then rename. Handle interrupt cleanly. Never prompt when stdin is not a terminal; fail with the flag to pass.

## Portability and verification
Use path libraries, set encodings explicitly, and avoid assuming a Unix shell. Test by invoking the entry point and asserting on stdout, stderr and exit status, including the failure cases.

## Common traps
- Printing a progress line into the same stream scripts are parsing.
- Flags that mean different things on different subcommands.
- Crashing with a broken pipe when output is cut off by another program.
- Secrets accepted as arguments, where they land in shell history.
