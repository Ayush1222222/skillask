"""Fixture skills. A unique module name, because other test folders have a conftest.py too."""
from __future__ import annotations

from pathlib import Path

import yaml

SKILLS = {
    "react-render-tuning": dict(
        name="React Render Tuning",
        description="Find and remove wasted React renders and heavy client bundles.",
        triggers_positive=["react component re-renders too often", "speed up a slow react list", "memoize expensive react components",
                           "reduce react bundle size", "profile react rendering performance", "useEffect runs in a loop"],
        triggers_negative=["Do NOT route here if the slowness is in a SQL query or the database",
                           "Do NOT route here if the task is only visual styling; use visual-polish instead"],
        file_signals=["package.json", "*.tsx", "*.jsx"],
    ),
    "query-tuning": dict(
        name="SQL Query Tuning",
        description="Read query plans, choose indexes and rewrite slow SQL.",
        triggers_positive=["optimize a slow sql query", "add the right database index", "explain analyze a postgres query plan",
                           "fix n+1 queries in the orm", "report query times out", "avoid full table scans"],
        triggers_negative=["Do NOT route here if the bottleneck is React rendering", "Do NOT route here if there is no database involved"],
        file_signals=["*.sql", "schema.prisma", "alembic.ini"],
    ),
    "api-guardrails": dict(
        name="API Guardrails",
        description="Harden HTTP endpoints: authentication, input validation, rate limits and safe errors.",
        triggers_positive=["secure a rest api endpoint", "add jwt authentication to the backend", "validate request input in fastapi",
                           "rate limit login attempts", "write an authenticated express route", "stop leaking stack traces from the api"],
        triggers_negative=["Do NOT route here if the work is a static marketing page", "Do NOT route here if only a SQL statement is slow"],
        file_signals=["pyproject.toml", "requirements.txt", "package.json"],
    ),
    "visual-polish": dict(
        name="Visual Polish",
        description="Design distinctive web interfaces and avoid templated looks.",
        triggers_positive=["design a landing page", "build a pricing page in html", "style a dashboard with tailwind",
                           "make the ui look less generic", "create a hero section", "redesign the marketing site"],
        triggers_negative=["Do NOT route here if the request is backend only", "Do NOT route here if the user wants marketing text without layout"],
        file_signals=["*.html", "*.css", "*.tsx", "package.json"],
    ),
    "pytest-coach": dict(
        name="Pytest Coach",
        description="Write focused Python tests with pytest fixtures and parametrization.",
        triggers_positive=["write pytest tests for a function", "increase unit test coverage", "mock an http client in tests",
                           "parametrize python tests", "fix a flaky test"],
        triggers_negative=["Do NOT route here if the project uses Jest or Vitest"],
        file_signals=["pyproject.toml", "conftest.py", "test_*.py"],
    ),
    "container-slim": dict(
        name="Container Slim",
        description="Write small, reproducible and non-root container images.",
        triggers_positive=["write a dockerfile", "shrink a docker image", "multi-stage docker build", "run the container as non-root",
                           "speed up docker layer caching"],
        triggers_negative=["Do NOT route here if the task is Kubernetes networking"],
        file_signals=["Dockerfile", "docker-compose.yml"],
    ),
    "commit-notes": dict(
        name="Commit Notes",
        description="Write clear commit messages and changelog entries.",
        triggers_positive=["write a commit message", "summarize the staged diff", "draft a changelog entry", "write a pull request description"],
        triggers_negative=["Do NOT route here if the user asks for code changes"],
        file_signals=[],
    ),
    "web-buddy": dict(
        name="Web Buddy", kind="distractor",
        description="Helps with anything about websites, web pages, apps and code.",
        triggers_positive=["build a website", "make a web page", "help with my web app", "fix the page", "improve the site", "write html"],
        triggers_negative=["Do NOT route here if a specialist skill fits"],
        file_signals=["package.json", "*.html"],
    ),
    "code-pal": dict(
        name="Code Pal", kind="distractor",
        description="A general assistant for writing, fixing and improving any code in any language.",
        triggers_positive=["write some code", "fix this bug", "improve my code", "add a feature", "make it faster", "write a function"],
        triggers_negative=[],
        file_signals=[],
    ),
}
RULE = {"id": "no-tab", "type": "regex", "pattern": "\\t", "files": ["*.txt"], "message": "Use spaces.", "severity": "error",
        "bad_example": "\tx", "good_example": "  x"}


def write_skill(folder: Path, skill_id: str, body: str | None = None, **fields) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    meta = {"id": skill_id, "name": skill_id, "description": "", "kind": "skill", "triggers_positive": [], "triggers_negative": [],
            "file_signals": [], "verification_rules": [RULE], **fields}
    path = folder / f"{skill_id}.md"
    body = body if body is not None else f"# {meta['name']}\n\n" + f"{meta['description']} Work in small steps and check the result.\n" * 20
    path.write_text(f"---\n{yaml.safe_dump(meta, sort_keys=False)}---\n\n{body}\n", encoding="utf-8")
    return path
