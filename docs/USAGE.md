# Using SkillAsk

The [README](../README.md) covers the install. The MCP server has [its own page](MCP.md).

## What was used

Ask your agent *"Which skill did SkillAsk use?"*. In a clone you can also type:

```bash
skillask used            # the last jobs
skillask used --page     # the same as a page in your browser
skillask used --clear    # delete the record
```

For each job it shows the start of your request, the skill, where it came from, and what else was found. If there was no skill, it says why.

- The record is `used.jsonl` in `~/.skillask/logs`, or in the folder set as `SKILLASK_LOG_DIR`. It is never sent anywhere.
- It holds the first 80 characters of a request. It never holds your answers or a skill's text. For the Claude Code hooks it holds the folder's name in place of the prompt.
- `SKILLASK_HISTORY=off` stops it. Your agent can then still tell you about the current session.
- It shows what your agent was given. SkillAsk can't see whether the agent followed it.
- `skillask think` and the website are not in it.

## Options

- **Your own key:** OpenAI, Anthropic, OpenRouter, Groq, Gemini, Mistral or DeepSeek, or your Claude Code sign-in. Your request then goes to that service and may cost money or use your plan. Tested against stand-ins, not with a real paid call. [How to set it](MCP.md#use-your-own-key-and-model)
- **A local model:** You don't need one for the MCP server, because your agent writes the questions. The terminal command `skillask think` and the website on your computer have no agent, so they need a model. Ollama, LM Studio, Jan, llama.cpp and vLLM are found by themselves in the terminal and on the website. Only Ollama was tried for real. [All settings](../.env.example)
- **Skills from GitHub:** [how the search works, and what is sent](MCP.md#skills-from-github)

Settings go in the `"env"` part of the JSON or in `~/.skillask/.env`. In a clone, they go in its `.env`.

## In the terminal

In a [clone](#the-website-on-your-computer), run `source .venv/bin/activate` first, on Windows `.venv\Scripts\activate`.

```bash
skillask think "keep track of the stock in my shop"   # needs a model
skillask route "Speed up this slow query"             # needs none
skillask find react performance                       # searches GitHub
skillask models                                       # what was found
skillask doctor                                       # what to fix
```

`think`, `route` and `find` also work without a clone:

```bash
uvx --from "skillask[mcp] @ https://github.com/Ayush1222222/skillask/archive/refs/heads/main.zip" skillask route "Speed up this slow query"
```

If no model answers, `think` gives your request back unchanged. It never makes up questions.

## Claude Code hooks, without questions

The hooks pick a skill for each prompt and check the files Claude writes against its rules. They need the clone. Use them or the MCP server in a project, not both.

```bash
skillask install --project /path/to/project
skillask status --project /path/to/project
skillask uninstall --project /path/to/project
```

`SKILLASK_DISABLED=1` turns them off for one session. If you move the clone, run `install` again. `skillask daemon` is optional and makes picking faster.

The router matches English software words. The checks look at whole files, not only at the change. Files written by shell commands aren't checked.

## The public website

[The website](https://ayush1222222.github.io/skillask/) does the whole job in your browser: the fixed questions, a skill, and a message to paste into your agent. It runs the same Python code as the installed version, with [Pyodide](https://pyodide.org), so there is no server and no model. The first time it loads about 7 MB.

- You choose the skill. The best match is ticked, and that isn't always right.
- Instead of a model that writes extra questions, the message tells your own agent to ask one to three. Untick it if you don't want that. We haven't tested yet how well this pasted version works; our tests were of the installed one.
- GitHub lets each internet address search about 60 pages an hour without an account. When that is used up, the page says so.

<a name="the-website-on-your-computer"></a>

## The website on your computer

To have a local model write questions for your request, run the site on your computer. You need Git and [Python 3.11 or newer](https://www.python.org/downloads/):

```bash
git clone https://github.com/Ayush1222222/skillask
cd skillask
python -m venv .venv
.venv/bin/pip install -e .      # Windows: .venv\Scripts\pip install -e .
.venv/bin/skillask serve       # Windows: .venv\Scripts\skillask serve
```

Open http://127.0.0.1:8765. For the model, install [Ollama](https://ollama.com/download) and run `ollama pull qwen3:1.7b` (1.4 GB, free).

## Web API

`skillask serve` answers only to this computer.

| Address | Send | Get |
|---|---|---|
| `GET /api/health` | | `ok`, `version` |
| `GET /api/models` | | `ready`, `chosen`, `found`, `message` |
| `POST /api/think` | `request`, `answers` (list of `question`, `answer`), `round` | `step` (`ask`, `go` or `not_asked`), `questions`, `message`, `reason`, `model` |
| `POST /api/route` | `prompt` | `skill`, `confidence`, `reason`, `candidates` |

```bash
curl http://127.0.0.1:8765/api/think -H "Content-Type: application/json" -d '{"request": "Write stock.py for our shop."}'
```

Send the answers and the `round` you got back to continue. There are at most 2 rounds of 4 questions. Two requests can think at the same time, and a third gets 429.
