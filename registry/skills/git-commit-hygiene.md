---
id: git-commit-hygiene
name: Git Commit Hygiene
description: Split work into reviewable commits, write clear messages and pull request descriptions, and recover from git mistakes safely. Use for commits, history cleanup and changelogs.
kind: skill
triggers_positive:
  - write a commit message for these changes
  - split this big diff into logical commits
  - clean up my branch history before review
  - I committed to the wrong branch
  - draft the pull request description
  - resolve this merge conflict
  - undo the last commit but keep my changes
triggers_negative:
  - Do NOT route here if the task is CI workflow configuration (that is GitHub Actions work).
  - Do NOT route here if the request is writing user documentation (that is technical documentation).
  - Do NOT route here if the task is changing code behaviour with no version control step.
file_signals: [".gitignore", ".gitattributes", "CHANGELOG.md"]
verification_rules:
  - id: conflict-marker
    type: regex
    flags: m
    pattern: |-
      ^(?:<{7}|>{7})[ \t]
    files: ["*"]
    message: Unresolved merge conflict marker.
    severity: error
    bad_example: '<<<<<<< HEAD'
    good_example: 'resolved line'
  - id: vague-changelog-entry
    type: regex
    flags: im
    pattern: |-
      ^[-*][ \t]+(?:various fixes|minor changes|misc(?:ellaneous)?(?: fixes)?|bug fixes|updates?|wip)\.?[ \t]*$
    files: ["CHANGELOG.md"]
    message: Entry says nothing. Name what changed for the user.
    severity: warning
    bad_example: '- Various fixes'
    good_example: '- Fix export dropping the last row'
---
# Git Commit Hygiene

History is read by someone debugging at a bad hour. Each commit should explain one decision.

## Before committing
Look at the status and the full diff. Stage deliberately by path or hunk; leave out secrets, local settings, build output and unrelated edits. If a secret was ever committed, rotating it matters more than rewriting history.

## Splitting
One logical change per commit, and each one builds and passes tests. Put pure moves and formatting in their own commits so real changes stay visible.

## Message
A subject under about 72 characters in the imperative ("Reject expired reset tokens"), a blank line, then why: the problem, the chosen approach, trade-offs and links to issues. Follow the repository's existing convention, including Conventional Commits if it uses them.

## Pull requests
State what changes for users, how it was verified, the risk and rollback, and where reviewers should look first. Say what was not tested.

## Safety
Check which branch you are on. Prefer additive fixes (revert, new commit) on shared branches. Rewrite only unpushed or solely owned history, and use force with lease. Before reset, clean or checkout that discards work, show what would be lost and keep a backup branch or stash. Commit and push only when asked.

## Conflicts
Understand what both sides intended, combine them, then run tests. Do not resolve by picking one side wholesale without reading it.

## Common traps
- A blanket add that sweeps in environment files or large binaries.
- Commits that mix a rename with edits, so the history of the file is lost.
- Force pushing over a colleague's commits.
- Messages that list the files changed, which the diff already shows.
