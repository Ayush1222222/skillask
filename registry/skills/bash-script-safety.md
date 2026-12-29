---
id: bash-script-safety
name: Bash Script Safety
description: Write and review shell scripts that fail loudly, quote correctly and do not destroy the wrong files. Use for Bash or sh scripts, deploy helpers and cron jobs.
kind: skill
triggers_positive:
  - write a shell script to back up this folder
  - this bash script deleted the wrong files
  - make the deploy script stop on errors
  - fix quoting problems with filenames containing spaces
  - review my cron job script
  - automate these terminal steps in bash
  - add cleanup when the script is interrupted
triggers_negative:
  - Do NOT route here if the script is a CI workflow definition (that is GitHub Actions work).
  - Do NOT route here if the program is large enough to be a real command-line application (that is CLI design).
  - Do NOT route here if the file is a Dockerfile (that is Dockerfile hardening).
file_signals: ["*.sh", "*.bash", "Makefile"]
verification_rules:
  - id: no-strict-mode
    type: regex_required
    flags: m
    pattern: |-
      ^[ \t]*set[ \t]+-[a-z]*e
    files: ["*.sh", "*.bash"]
    message: No set -e. Start with set -euo pipefail (set -eu for sh), or handle each failure.
    severity: warning
    bad_example: 'echo hi'
    good_example: 'set -euo pipefail'
  - id: rm-rf-unguarded-var
    type: regex
    pattern: |-
      \brm[ \t]+-[a-zA-Z]*(?:rf|fr)[a-zA-Z]*[ \t]+["']?\$\{?[A-Za-z_]\w*\}?["']?/
    files: ["*.sh", "*.bash"]
    message: An empty variable turns this into a delete from root. Use "${VAR:?}/...".
    severity: error
    bad_example: 'rm -rf "$BUILD_DIR/"'
    good_example: 'rm -rf -- "${BUILD_DIR:?}/cache"'
  - id: pipe-download-to-shell
    type: regex
    pattern: |-
      \b(?:curl|wget)\b[^\n|]{0,200}\|[ \t]*(?:sudo[ \t]+)?(?:ba|z)?sh\b
    files: ["*.sh", "*.bash", "Makefile"]
    message: Running a download unread. Save it, verify a checksum, then run.
    severity: error
    bad_example: 'curl -s https://example.com/x | sh'
    good_example: 'curl -fsSLo x.sh https://example.com/x'
  - id: parse-ls
    type: regex
    pattern: |-
      \bfor[ \t]+\w+[ \t]+in[ \t]+\$\(\s*ls\b
    files: ["*.sh", "*.bash"]
    message: Parsing ls breaks on spaces. Use a glob.
    severity: warning
    bad_example: 'for f in $(ls *.log); do'
    good_example: 'for f in ./*.log; do'
---
# Bash Script Safety

The shell continues after errors, splits unquoted values and expands empty variables to nothing. Write against all three.

## Skeleton
A `bash` shebang if you use Bash features, then `set -euo pipefail`. Know the limits: `-e` is ignored inside conditions, and a command substitution in an argument can hide failure. Check important commands explicitly.

## Quoting and input
- Quote every expansion: `"$var"`, `"$@"`, arrays as `"${files[@]}"`.
- Use `--` before file arguments that might start with a dash.
- Iterate with globs or `find -print0` and `read -r -d ''`, never over command output.
- Validate arguments and print usage with a non-zero exit.

## Destructive steps
Resolve and print the target, refuse empty or root-like paths, offer a dry run, and move to a backup location where possible. Use `mktemp` for temporary paths and a `trap` on EXIT to clean them.

## Robustness
Check required tools exist, make reruns safe, lock cron jobs against overlap, set timeouts on network calls and log to stderr. Keep secrets out of arguments, where other users can see them.

## Verify
Run a linter such as ShellCheck if available, then execute with test data including names with spaces and an unset variable. If it was not run, say so. When logic grows past a screen or needs data structures, move to a real language.

## Common traps
- `cd` without checking it worked, so later commands run in the wrong directory.
- `local x=$(cmd)` masking the exit status of `cmd`.
- Scripts saved with Windows line endings, which break the shebang.
- Cron jobs that rely on an interactive PATH or working directory.
