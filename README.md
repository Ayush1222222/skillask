# SkillGate

SkillGate asks what your request forgot, picks a tested skill, and hands your request with your answers to a coding agent.

You write "keep track of the stock in my shop". It asks who uses it, how often, and what must never go wrong. Your answers go into the message for the agent. The model's own guesses don't: they are shown to you, and left out.

It runs on your own computer with a free, open model. No account or key is needed.

## Start in 3 minutes

You need [Python 3.11 or newer](https://www.python.org/downloads/), [Ollama](https://ollama.com/download) and Git.

```bash
git clone https://github.com/Ayush1222222/skillgate
cd skillgate
ollama pull qwen3:1.7b          # 1.4 GB
python -m venv .venv
.venv/bin/pip install -e .      # Windows: .venv\Scripts\pip install -e .
.venv/bin/skillgate serve       # Windows: .venv\Scripts\skillgate serve
```

Open http://127.0.0.1:8765 and go to "Try it". Or stay in the terminal:

```bash
source .venv/bin/activate      # Windows: .venv\Scripts\activate
skillgate think "keep track of the stock in my shop"
skillgate models      # what was found, and what would be used
skillgate doctor      # what to fix
```

If no model answers, SkillGate says so and gives your request back unchanged. It never makes up questions.

## Use it as an MCP server

Then your agent calls SkillGate itself, and there is nothing to copy. It asks you fixed questions, offers to search GitHub for a skill, and keeps the skill locked until you have answered.

```bash
.venv/bin/pip install -e ".[mcp]"      # Windows: .venv\Scripts\pip install -e ".[mcp]"
claude mcp add --scope user skillgate -- /full/path/to/skillgate/.venv/bin/skillgate mcp
```

The agent you already use does the thinking, so no key is needed. You can also give it your own key and model. How it works, other clients, GitHub search and keys: [docs/MCP.md](docs/MCP.md).

## Use another model

| You have | Set in `.env` | Leaves your computer |
|---|---|---|
| Ollama, LM Studio, Jan, llama.cpp or vLLM on its usual port | nothing, it is found | no |
| One of those on another port | `SKILLGATE_PROVIDER=openai`, `SKILLGATE_BASE_URL`, `SKILLGATE_MODEL` | no |
| A key for OpenAI, OpenRouter, Groq, Gemini, Mistral or DeepSeek | `SKILLGATE_PROVIDER` with its name in small letters, `SKILLGATE_MODEL`, `SKILLGATE_API_KEY` | **yes, and it may cost money** |
| An Anthropic key | `SKILLGATE_PROVIDER=anthropic`, `SKILLGATE_API_KEY` | **yes, and it costs money** |
| Claude Code, signed in | `SKILLGATE_PROVIDER=claude-code` | **yes, and it uses your plan** |

Copy `.env.example` to `.env` to start. Without settings, SkillGate only looks on this computer and never picks a cloud model. For one run, use `--provider` and `--model`.

What was tried for real: Ollama with two small models ([docs/LOCAL_MODELS.md](docs/LOCAL_MODELS.md)). The other servers and the cloud services were tested against stand-ins only. Please report what breaks.

## Use it inside Claude Code

SkillGate can also pick a skill for each prompt you type in Claude Code, and check the files Claude writes against that skill's rules.

```bash
skillgate install --project /path/to/project
skillgate status --project /path/to/project
skillgate uninstall --project /path/to/project
skillgate route "Speed up this slow query"
```

`SKILLGATE_DISABLED=1` turns the hooks off for one session. If you move this folder, run `install` again. `skillgate daemon` keeps the router loaded, so that prompts route faster. It is optional.

Picking a skill needs no model and no network. Skills are in `registry/skills/`.

## Web API

`skillgate serve` answers only to this computer.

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

## Security

The server listens on 127.0.0.1 only, refuses other websites, and doesn't write down what you type. A page can't choose the model, its address, a key or a file. Keys come from the environment or `.env` and are never shown. Details and how to report a problem: [SECURITY.md](SECURITY.md).

## What we measured, and what we didn't

| Result | Limits |
|---|---|
| Programs that held up went from 1 of 8 to 7 of 8 when SkillGate asked first | Two jobs. The person answering was simulated. **Asked by Claude Sonnet, not by a small local model** |
| The right skill was loaded in 16 of 16 runs. Claude Haiku alone opened it in 1 of 16 | It also loads a skill when none is needed: 13 of 80 new messages |
| Given the MCP server's instructions, Claude Sonnet chose the right skill for 30 of 30 new jobs and none for 30 of 30 messages that need none. The router alone: 25 and 24 | Simulated, ten messages in one call, one run. An earlier wording got 29 and 30. A model wrote the messages. Not measured: whether the programs get better |
| 10 of 11 projects looked better with our bold style | The project's author cast all the votes, and picked the style from the first five. On the six later projects it won 5 and tied 1 |
| On everyday coding, a skill did **not** make more tests pass: 207 of 208 with, 208 of 208 without | |

With a local model, the first questions are now fixed ones and the model only chooses between skills the router found. Small local models ask weaker questions than Sonnet. In our short trial they often named the wrong skill, and one of them sometimes asked nothing about a very vague request. Nobody has measured yet whether their questions lead to better programs.

Other limits: the router matches English software words. Checks look at whole files. Files written by shell commands aren't checked. Read a skill before you add it.

All findings, including the ones that went against us: [docs/FINDINGS.md](docs/FINDINGS.md). The paper: [read the PDF](paper/skillgate.pdf), [source](paper/), and [where each number comes from](paper/CLAIMS.md). The website is in [site/](site/), and how the parts fit together is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Help out

Critical readers are the most useful help right now. The questions we can't settle alone are in [paper/OPEN_QUESTIONS.md](paper/OPEN_QUESTIONS.md). Open an issue to answer one, or see [CONTRIBUTING.md](CONTRIBUTING.md) to change something.

[MIT license](LICENSE). The fonts and scripts in `site/` have their own licenses in `site/licenses/`. Product names and logos belong to their owners.
