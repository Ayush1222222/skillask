---
name: readme-writer
description: Writes or repairs this project's README so that a stranger understands SkillGate in ten seconds and has it running in two minutes. Use for any change to README.md, the MCP setup snippets or the pictures in docs/images.
---

# README writer

A reader arrives from a link, on a phone or between two tasks. They ask, in this order: what is it, does it look serious, how do I get it, does it work, what's the catch. Answer in that order.

## Order of the page

1. **Logo, name, one sentence.** Centred. The sentence says what it does for the reader, not what it is built from.
2. **A row of links**: install, website, paper, docs. At most four badges, and only live ones (tests, license, Python version). No badge walls.
3. **The picture that explains it**, directly under the links. `docs/images/shop.gif` shows the same shop with and without the question. Give it a caption with the limits of that test.
4. **Install.** The JSON to paste comes first, then one table with where to paste it for each tool. A reader must not need to scroll past anything to find it.
5. **What happens then**: a short real example of the questions.
6. **What it does**, as four or five short points at most.
7. **Website**: picture, and how to open it.
8. **Results with their limits**, in one table. A limit stands next to its number, not in a footnote.
9. **Options**: own key, local model, GitHub search. One line each, with a link to the page that explains it.
10. **More, contributing, license.** Links only.

Leave out: a table of contents, "Features" lists that repeat the intro, API reference (link to it), project history.

## Setup snippets

- `docs/mcp.json` is the one source. The JSON in the README must be identical, and so must the Cursor link. `tests/brain/test_package.py` checks both.
- Say what must be installed first, before the JSON, with the one command that downloads SkillGate. Without it the first start can take longer than a tool waits.
- Only name a tool and a file path that its official documentation confirms. Say which tools were really tried.
- If the reader already has other servers in the file, tell them to add only the inner part.
- Never put a real key, a user name or a path from somebody's computer in an example.

## Words

- Plain English, short sentences, "you". No "seamless", "powerful", "supercharge", "revolutionary", "effortless", "simply", "just". No emojis, no exclamation marks, no em dashes.
- Every number comes from `docs/FINDINGS.md`, `docs/MCP.md` or `paper/CLAIMS.md` and keeps its meaning. If a limit is written there, a short form of it goes next to the number.
- Don't promise what wasn't measured. "Whether programs get better with the MCP server is not measured" is a sentence worth keeping.
- Say a thing once.

## GitHub's rules

- Allowed HTML: `<p align="center">`, `<img width>`, `<a>`, `<br>`, `<details>`, `<table>`, `<picture>`. No CSS, no scripts.
- Links to files are relative. Every picture has alt text that says what it shows.
- It must read well in light and dark mode, and at phone width: tables have at most three columns, code lines wrap badly, so keep them short.
- `<details>` is for things few readers need, never for the install JSON.

## Before you finish

1. Every relative link and picture exists.
2. Every command and option exists in the code. Look, don't remember.
3. Run `python -m pytest -q tests/brain/test_package.py`.
4. Read only the first screen. Would a stranger know what this is and how to get it?
5. Cut a tenth.
