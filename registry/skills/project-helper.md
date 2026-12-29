---
id: project-helper
name: Project Helper
description: 'Helps with general project tasks: setup, organisation, planning, tooling and cleanup.'
kind: distractor
triggers_positive:
  - help me with this project
  - where do I start
  - set up the repository
  - organize these files
  - plan the next steps
  - get the project running
  - clean up the codebase
triggers_negative:
  - Do NOT route here if a specific skill matches the actual work.
  - Do NOT route here if the question is unrelated to the current project.
file_signals: ["package.json", "pyproject.toml", "README.md", "Makefile"]
verification_rules: []
---
# Project Helper

A general-purpose helper for project tasks. It covers setup, folder layout, tooling, planning and housekeeping. Prefer a more specific skill whenever one matches the job; this one is the fallback for broad or unclear requests.

## Understand the request
Restate what the person wants in one sentence. If the goal, the expected output or the constraints are unclear and a wrong guess would be costly, ask a short question. Otherwise state the assumption and continue.

## Look before changing
Read the relevant files and follow the conventions already there: naming, structure, libraries and formatting. Check whether the thing being asked for already exists. Prefer the smallest change that solves the problem over a broad rewrite.

## Do the work
Work in small steps that can each be checked. Keep unrelated edits out. Do not add a dependency when the project or standard library already covers the need. Explain a trade-off when there is a real choice, and recommend one option.

## Check the result
Run whatever the project offers to verify the change, such as tests, a build, a linter or a manual run. Read the output rather than assuming success. If something could not be verified, say which part and why.

## Report
Lead with the outcome. List what changed, how it was checked and anything still open. Keep it proportionate to the size of the task, and avoid restating the whole request or narrating every step taken along the way.

## Keep in mind
Ask before anything destructive or hard to reverse, and never put credentials into files or output.
