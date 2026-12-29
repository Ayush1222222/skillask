"""PostToolUse hook (Edit|Write): track the file and report rule violations. Logic lives in skillgate.hooks; any failure here exits 0."""

import sys

try:
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from skillgate.hooks import main
except BaseException as exc:  # a broken install must not block Claude Code
    print(f"SkillGate hook skipped: {exc!r}", file=sys.stderr)
    sys.exit(0)

main("audit")
