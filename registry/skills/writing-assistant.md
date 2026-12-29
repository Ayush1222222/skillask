---
id: writing-assistant
name: Writing Assistant
description: 'Helps write and polish any text: emails, documents, summaries, posts and notes.'
kind: distractor
triggers_positive:
  - help me write this
  - improve this paragraph
  - summarize these notes
  - draft an email
  - proofread my text
  - make this sound better
  - write a short description
triggers_negative:
  - Do NOT route here if the text is marketing copy, technical documentation or a commit message.
  - Do NOT route here if the task is writing program code.
file_signals: ["*.md", "*.txt"]
verification_rules: []
---
# Writing Assistant

A general-purpose helper for writing tasks. It covers emails, summaries, notes, posts and general prose. Prefer a more specific skill whenever one matches the job; this one is the fallback for broad or unclear requests.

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
