---
id: github-actions-ci
name: GitHub Actions CI
description: Author and fix GitHub Actions workflows with safe permissions, pinned actions, caching and matrices. Use when setting up or debugging CI and release pipelines on GitHub.
kind: skill
triggers_positive:
  - set up CI for this repository
  - run tests on every pull request
  - our workflow fails only on GitHub
  - speed up the pipeline with caching
  - add a release workflow for tags
  - test against several Python versions in CI
  - lock down the workflow token permissions
triggers_negative:
  - Do NOT route here if the task is writing the tests themselves (that is test authoring).
  - Do NOT route here if the work is the container image definition (that is Dockerfile hardening).
  - Do NOT route here if the request is about commit messages or branching habits (that is git hygiene).
file_signals: [".github/workflows/*.yml", ".github/workflows/*.yaml", "action.yml"]
verification_rules:
  - id: action-mutable-ref
    type: regex
    flags: m
    pattern: |-
      ^[ \t-]*uses:[ \t]*["']?[\w.-]+/[\w./-]+@(?:main|master|latest)\b
    files: ["*.yml", "*.yaml"]
    message: Action pinned to a moving branch. Use a release tag or full commit SHA.
    severity: error
    bad_example: '      - uses: actions/checkout@main'
    good_example: '      - uses: actions/checkout@v4'
  - id: write-all-permissions
    type: regex
    flags: m
    pattern: |-
      ^[ \t]*permissions:[ \t]*write-all\b
    files: ["*.yml", "*.yaml"]
    message: Token can write everything. Grant only the scopes the job needs.
    severity: error
    bad_example: 'permissions: write-all'
    good_example: 'permissions: read-all'
  - id: untrusted-input-in-run
    type: regex
    flags: m
    pattern: |-
      ^[ \t-]*run:[^\n]{0,200}\$\{\{\s*github\.(?:event\.(?:issue|pull_request|comment|head_commit)\.(?:title|body|message|head\.ref)|head_ref)\b
    files: ["*.yml", "*.yaml"]
    message: User-controlled text expanded into a shell command. Pass it through env and quote it.
    severity: error
    bad_example: '  - run: echo "${{ github.event.issue.title }}"'
    good_example: '  - run: echo "$TITLE"'
  - id: pull-request-target
    type: regex
    flags: m
    pattern: |-
      ^[ \t]*pull_request_target:
    files: ["*.yml", "*.yaml"]
    message: pull_request_target runs with secrets. Never check out and execute the fork's code under it.
    severity: warning
    bad_example: '  pull_request_target:'
    good_example: '  pull_request:'
---
# GitHub Actions CI

A workflow is production code that holds credentials. Keep it small, pinned and least-privileged.

## Design
Decide the triggers, the checks that must block a merge, and what may run with secrets. Separate the test workflow (runs on pull requests, no secrets) from publishing (runs on protected tags or main, inside an environment with approval).

## Safety
- Set top-level `permissions: contents: read` and widen per job.
- Pin third-party actions to a full commit SHA with the version in a comment.
- Treat titles, bodies and branch names as hostile: place them in `env` and reference the quoted variable.
- Prefer OpenID Connect over long-lived cloud keys.

## Speed and reliability
Use the setup action's built-in dependency cache keyed on the lockfile. Install from the lockfile. Add `concurrency` with cancel-in-progress for pull requests, a `timeout-minutes` on every job, and a matrix only for combinations you actually support. Set `fail-fast: false` when you need every result.

## Debugging
Read the first failing step's log before editing. Compare runner OS, tool versions, environment variables, shell and line endings with local runs. Reproduce the command locally where possible, and add a temporary diagnostic step rather than guessing repeatedly.

## Verify
Validate the YAML, check each expression and path filter, and say plainly if the workflow has not been run on GitHub yet.

## Common traps
- Required checks that never report because a path filter skipped the workflow.
- Shallow checkout breaking version or changelog tooling.
- A cache key with no lockfile hash, serving stale dependencies.
- Secrets assumed present on pull requests from forks.
