"""Short genuine requests, many with one telling word. Written before the router was changed."""
import json
from pathlib import Path

ROWS = """write tests for utils.py|python-test-author
add pytest tests for the parser|python-test-author
fix my Dockerfile|dockerfile-hardening
make this dockerfile smaller|dockerfile-hardening
this regex is slow|regex-safety
review my terraform|terraform-review
check the terraform plan before I apply|terraform-review
optimize this sql query|sql-query-optimizer
query takes 40 seconds|sql-query-optimizer
add an index for this postgres query|sql-query-optimizer
write a migration to drop this column|db-migration-safety
cache this endpoint in redis|caching-strategy
invalidate the cache when a user updates|caching-strategy
fix the github actions workflow|github-actions-ci
write a commit message|git-commit-hygiene
split this into smaller commits|git-commit-hygiene
harden this bash script|bash-script-safety
fix my shell script, it breaks on spaces|bash-script-safety
refactor this python file|python-refactoring
component rerenders on every keystroke|react-perf-audit
get rid of any in these types|typescript-strictness
check accessibility on the modal|accessibility-audit
asyncio tasks never finish|python-async-correctness
secure this api|backend-api-hardening
add retries and logging to the client|error-handling-observability
rewrite the hero headline|landing-copy-deslop
the landing page looks generic|frontend-deslop
add a --json flag to the cli|cli-tool-design"""
rows = [dict(zip(("prompt", "skill"), line.split("|"))) for line in ROWS.splitlines()]
home = Path(__file__).parent
missing = [r["skill"] for r in rows if not (home.parent.parent / "registry" / "skills" / f"{r['skill']}.md").exists()]
assert not missing, missing
(home / "short.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
