---
id: technical-docs-writer
name: Technical Docs Writer
description: Write accurate READMEs, how-to guides, API references and architecture notes that are checked against the code. Use when developers need documentation for a project or feature.
kind: skill
triggers_positive:
  - write a README for this project
  - document this API for other developers
  - add a getting started guide
  - explain the architecture in a markdown doc
  - the setup instructions are out of date
  - write a runbook for the on-call engineer
  - add docstrings to the public functions
triggers_negative:
  - Do NOT route here if the text is marketing or launch copy (that is landing page copy editing).
  - Do NOT route here if the request is a commit message or PR description (that is git hygiene).
  - Do NOT route here if the task is building a web page layout (that is frontend UI work).
file_signals: ["README.md", "docs/*", "*.md", "*.mdx", "*.rst", "mkdocs.yml"]
verification_rules:
  - id: unfinished-placeholder
    type: regex
    pattern: |-
      \b(?:TBD|FIXME)\b|\[(?:insert|add|your) [^\]\n]{1,40}\](?!\()|lorem ipsum
    files: ["README.md", "*.mdx", "*.rst"]
    message: Unfinished placeholder. Fill it from the code or mark the gap explicitly for the user.
    severity: warning
    bad_example: 'Licence: [insert licence]'
    good_example: 'Licence: MIT'
  - id: minimising-words
    type: regex
    flags: i
    pattern: |-
      \b(?:simply|obviously|of course|it's easy|as you know)\b
    files: ["README.md", "*.mdx", "*.rst"]
    message: Words that judge the reader. Delete them.
    severity: warning
    bad_example: 'Simply run the server.'
    good_example: 'Run the server.'
  - id: broken-empty-link
    type: regex
    pattern: |-
      (?<![\w\])`.])\[[^\]\n]{1,80}\]\(\s*#?\s*\)
    files: ["*.md", "*.mdx"]
    message: Link with no target.
    severity: error
    bad_example: 'See [the guide]().'
    good_example: 'See [the guide](docs/guide.md).'
---
# Technical Docs Writer

Documentation is wrong the moment it disagrees with the code, so read the code and run the commands.

## Pick one job per document
- Tutorial: a newcomer reaches a working result by following steps.
- How-to: a competent user completes a specific task.
- Reference: every option, type and error, consistent and complete.
- Explanation: why the system is shaped this way.
Mixing these makes each harder to use.

## README order
What it is and who it is for in two sentences, requirements with versions, install, the smallest working example with its expected output, common tasks, configuration, troubleshooting, then contributing and licence.

## Accuracy
Copy commands from the actual scripts and config. Run each one, or say which you could not run. Check names, flags, paths and defaults against source. Show platform differences where commands differ.

## Style
Second person, present tense, short sentences. Put the condition before the action ("If the port is taken, set PORT"). Code blocks carry a language tag and can be pasted without editing prompts out. Use one term for one thing. Link to the source of truth instead of duplicating it.

## Finish
Check links and anchors, remove sections with nothing to say, and list the claims that still need confirmation from someone who knows.

## Common traps
- Install steps that only work on the author's machine.
- Version numbers and defaults typed from memory.
- Screenshots where copyable text is needed.
- Documenting internal helpers while the public entry point has no example.
