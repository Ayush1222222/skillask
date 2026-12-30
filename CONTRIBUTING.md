# Contributing

You don't need to write code to help. Useful things:

- Try `skillask think` on something you really want built, and tell us which questions were useless or missing.
- Try a model or server we haven't: `skillask models`, then `skillask think`. Say which model, how long it took, and what it asked.
- Read the [paper](paper/) or the [findings](docs/FINDINGS.md) and point at the weakest claim.

Leave private text out of your report. For a security problem, read [SECURITY.md](SECURITY.md) first.

## Set up

```bash
python -m venv .venv
.venv/bin/pip install -e . pytest numpy     # Windows: .venv\Scripts\pip
.venv/bin/python -m pytest -q
```

The tests need no model, key or network. They take several minutes. `pytest tests/brain` covers the asking step and the web server and takes about a minute.

## The website

`site/index.html`, `site/app.js` and `site/skillask-website.html` are built. Change `site/build/page.html`, `site/build/main.js` or `site/style.css`, then:

```bash
cd site/build
npm ci
python make.py
```

The skill finder in the page runs the code in `src/` with Pyodide. `python engine.py <folder>` puts it in a folder with the built site. The website is published that way, and the engine isn't kept in the repo. Where it is missing, as with `skillask serve`, the page works without it.

## Rules for changes

- Core code uses the standard library and PyYAML. Ask before adding a dependency.
- Anything that sends text out of the computer must be off until the owner turns it on.
- When something fails, say so. Never replace a failed answer with a made-up one.
- Text from a person or a model goes on the page as text, never as HTML.
- New behaviour needs a test. Fix the cause of a failing test, don't loosen it.
- Numbers need their source and their limits. Files listed in `benchmarks/freeze.json` belong to a registered test: don't edit them.
- A new skill goes in `registry/skills/`. The form is in [docs/CONTRACT.md](docs/CONTRACT.md), and `skillask lint` checks it.
