<p align="center"><img src="site/logo.svg" width="112" alt="SkillAsk logo: an orange S on a white coin"></p>

<h1 align="center">SkillAsk</h1>

<p align="center"><b>It asks before your agent builds.</b><br>
You leave out one detail, and the program breaks on a busy day.<br>
SkillAsk asks for that detail first, then finds a skill that fits.</p>

<p align="center">
<a href="#install">Install</a> ·
<a href="https://ayush1222222.github.io/skillask/">Try it</a> ·
<a href="https://ayush1222222.github.io/skillask/gains/">Skill gains</a> ·
<a href="paper/skillask.pdf">Paper</a> ·
<a href="docs/MCP.md">Docs</a>
</p>

<p align="center">
<a href="https://github.com/Ayush1222222/skillask/actions/workflows/tests.yml"><img src="https://github.com/Ayush1222222/skillask/actions/workflows/tests.yml/badge.svg" alt="Status of the tests"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-ff6a13" alt="MIT license"></a>
<a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.11+-ff6a13" alt="Python 3.11 or newer"></a>
</p>

<p align="center"><img src="docs/images/shop.gif" width="880" alt="Two shops make the same 12 sales. Nobody asked: 3 counted, 4 sold but never counted, 5 crashed. SkillAsk asked first: all 12 counted."></p>

**Same request, 12 sales at once.** The left side is the worst of four programs built without the question. All four together counted 27 of 48 sales. The four built after asking counted 48 of 48.

This is one job, replayed once per program on one PC. The person answering was simulated, and we had improved the questions on this job. Claude Sonnet asked, before the MCP server existed.

## Install

**1.** Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run this once. It downloads SkillAsk, so that your tool doesn't have to wait for it:

```bash
uvx --from "skillask[mcp] @ https://github.com/Ayush1222222/skillask/archive/refs/heads/main.zip" skillask --help
```

**2.** Paste this into your tool's MCP file:

```json
{
  "mcpServers": {
    "skillask": {
      "command": "uvx",
      "args": [
        "--from",
        "skillask[mcp] @ https://github.com/Ayush1222222/skillask/archive/refs/heads/main.zip",
        "skillask",
        "mcp"
      ]
    }
  }
}
```

Other servers in the file already? Add only the `"skillask"` part.

| Tool | Where to paste it |
|---|---|
| **Claude Code** | `.mcp.json` in the project folder |
| **Cursor** | `~/.cursor/mcp.json`, or `.cursor/mcp.json` for one project |
| **Windsurf** | `~/.codeium/windsurf/mcp_config.json` |
| **Claude Desktop** | `claude_desktop_config.json` in `%APPDATA%\Claude\` (Windows) or `~/Library/Application Support/Claude/` (macOS) |
| **VS Code with Copilot** | `.mcp.json` in the workspace, or `~/.copilot/mcp-config.json` |

**Cursor, in one click:** [Add SkillAsk to Cursor](https://cursor.com/en-US/install-mcp?name=skillask&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJza2lsbGFza1ttY3BdIEAgaHR0cHM6Ly9naXRodWIuY29tL0F5dXNoMTIyMjIyMi9za2lsbGFzay9hcmNoaXZlL3JlZnMvaGVhZHMvbWFpbi56aXAiLCJza2lsbGFzayIsIm1jcCJdfQ%3D%3D)

**Claude Code, for all your projects:**

```bash
claude mcp add --scope user skillask -- uvx --from "skillask[mcp] @ https://github.com/Ayush1222222/skillask/archive/refs/heads/main.zip" skillask mcp
```

For Codex, start that line with `codex mcp add skillask --`. For the Antigravity CLI, use `agy mcp add skillask --`.

**3.** Start a new session and ask for something you want built. If your tool says that the server failed, repeat step 1 and start it again.

We tried Claude Code and a plain MCP client. The other setups and the Cursor link are untried, and come from each tool's documentation. [Tell us what breaks](https://github.com/Ayush1222222/skillask/issues). Updating, removing and fixing: [docs/MCP.md](docs/MCP.md).

## What happens then

```mermaid
flowchart LR
  you([You ask for<br>a program]) --> fixed[SkillAsk asks the<br>main questions]
  fixed --> own[Your agent adds<br>1 to 3 of its own]
  own --> ans([You answer])
  ans --> lock{All<br>answered?}
  lock -- no --> ans
  lock -- yes --> build[Your agent builds,<br>with a skill<br>if one fits]
  build ~~~ gap[...........]
  classDef code fill:#ff6a13,stroke:#ff6a13,color:#ffffff
  classDef hide fill:transparent,stroke:transparent,color:transparent
  class fixed,lock code
  class gap hide
```

Orange is SkillAsk's own code. The rest is you and the agent you already use.

You type: *"Keep track of the stock in my shop."* Before any code, you get questions with answers to choose from:

| SkillAsk asks | You might say |
|---|---|
| Who will use this, and will several people use it at the same moment? | Several people at the same moment |
| How often will it run or be used? | Every day |
| What should happen when it stops halfway or gets bad input? | Never lose or double anything, whatever happens |
| Which skill should guide the work? | Search GitHub for one |

Your agent also writes one to three questions made for your request. For a shop: "Can two tills sell at the same moment?" Then it starts with your request, your answers and the skill you chose. If it doesn't call SkillAsk by itself, ask it to.

## What it does

- **Asks what you forgot.** The main questions are fixed in code, so no model can forget them. One is skipped only if your request already answers it. On top, your agent must write questions made for your request, unless nothing else is open.
- **Waits for you.** The skill stays locked while a question is open. The agent is told not to answer for you, but code can't check that.
- **Finds a skill, or none.** From its own library, or from GitHub if you say yes. Most of its own skills are not tested yet, and a GitHub skill is a stranger's text, so read it first.
- **Needs no extra key.** The agent you already use does the thinking. SkillAsk sends nothing you typed anywhere else, unless you choose GitHub or another model.

<a name="start-in-3-minutes"></a>

## Website

<p align="center"><a href="https://ayush1222222.github.io/skillask/"><img src="docs/images/website.png" width="880" alt="The SkillAsk website: the words It asks before Claude builds, next to a large white coin with an orange S"></a></p>

**[Open the website](https://ayush1222222.github.io/skillask/)** and type what you want built. It asks the fixed questions right in the page and gives you a message for your coding agent. Nothing to install, and what you type stays in your browser.

**[Skill gains](https://ayush1222222.github.io/skillask/gains/)** shows how much skills help, by kind of job and by model, from public SkillsBench runs. Source: [skill-gains/](skill-gains/).

To get questions made for your request, run the site on your computer with a model. You need Git and [Python 3.11 or newer](https://www.python.org/downloads/):

```bash
git clone https://github.com/Ayush1222222/skillask
cd skillask
python -m venv .venv
.venv/bin/pip install -e .      # Windows: .venv\Scripts\pip install -e .
.venv/bin/skillask serve       # Windows: .venv\Scripts\skillask serve
```

Open http://127.0.0.1:8765. For the model, install [Ollama](https://ollama.com/download) and run `ollama pull qwen3:1.7b` (1.4 GB, free).

## Does it work?

| We measured | Result | Limits |
|---|---|---|
| Programs that held up | **1 of 8 without asking, 7 of 8 with** | Two jobs, four simulated conversations. By our own rule it helped on one of the two. Claude Sonnet asked and Haiku built, no small local model |
| Checks passed with the MCP server's questions | **12 of 32** with the request alone, **18** with the fixed questions, **24** with your agent's own too | One new job, four programs each way, a simulated person. **No program passed all eight of its checks**; the best passed seven. [Details](evidence/custom_questions/RESULTS.md) |
| Right skill chosen, given the MCP server's instructions | **30 of 30 jobs**, and none for 30 of 30 messages that need none | Simulated with Sonnet, one run, messages written by a model. An earlier wording got 29 and 30. The router alone: 25 and 24 |
| Right skill loaded by the Claude Code hooks | **16 of 16 runs**, against 1 of 16 for Claude Haiku alone | Small early test. On 160 new messages: the right skill for 68 of 80 jobs, a needless one for 13 of 80 others |
| Looks, with our bold style | **Better in 10 of 11 projects**, 1 tie | The project's author cast all the votes, and picked the style on the first five. The later six: 5 wins, 1 tie |
| Tests passed on everyday coding | **No gain**: 207 of 208 with a skill, 208 of 208 without | Haiku, 16 runs each way. Two tasks were weak: most or all of their tests pass before any work is done |

**What a missing answer does:** in the tool library test nobody told eight of the programs how long a loan lasts. All eight made up a number, 7 or 14 days. The right one was 21.

**Not measured:** whether the lock on the skill or the GitHub search leads to better programs, and questions from a small local model. Those were weaker in our [short trial](docs/LOCAL_MODELS.md).

All results, also those against us: [findings](docs/FINDINGS.md). Sources of the paper's numbers: [claims](paper/CLAIMS.md).

## Options

- **Your own key:** OpenAI, Anthropic, OpenRouter, Groq, Gemini, Mistral or DeepSeek, or your Claude Code sign-in. Your request then goes to that service and may cost money or use your plan. Tested against stand-ins, not with a real paid call. [How to set it](docs/MCP.md#use-your-own-key-and-model)
- **A local model:** You don't need one for the MCP server, because your agent writes the questions. The terminal command `skillask think` and the website on your computer have no agent, so they need a model. Ollama, LM Studio, Jan, llama.cpp and vLLM are found by themselves in the terminal and on the website. Only Ollama was tried for real. [All settings](.env.example)
- **Skills from GitHub:** [how the search works, and what is sent](docs/MCP.md#skills-from-github)

Settings go in the `"env"` part of the JSON or in `~/.skillask/.env`. In a clone, they go in its `.env`.

<details>
<summary><b>In the terminal</b></summary>

In the clone above, run `source .venv/bin/activate` first, on Windows `.venv\Scripts\activate`.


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

</details>

<details>
<summary><b>Claude Code hooks, without questions</b></summary>

The hooks pick a skill for each prompt and check the files Claude writes against its rules. They need the clone. Use them or the MCP server in a project, not both.

```bash
skillask install --project /path/to/project
skillask status --project /path/to/project
skillask uninstall --project /path/to/project
```

`SKILLASK_DISABLED=1` turns them off for one session. If you move the clone, run `install` again. `skillask daemon` is optional and makes picking faster.

The router matches English software words. The checks look at whole files, not only at the change. Files written by shell commands aren't checked.

</details>

<details>
<summary><b>Web API</b></summary>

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

</details>

## More

[MCP server](docs/MCP.md) · [How the parts fit together](docs/ARCHITECTURE.md) · [Security](SECURITY.md) · [Paper source](paper/) · [Open questions](paper/OPEN_QUESTIONS.md) · [Website source](site/)

Critical readers are the most useful help right now: [CONTRIBUTING.md](CONTRIBUTING.md).

[MIT license](LICENSE). The fonts and scripts in `site/` have their own licenses in `site/licenses/`, and the fonts and data in `skill-gains/` have theirs in `skill-gains/licenses/`. Product names and logos belong to their owners.
