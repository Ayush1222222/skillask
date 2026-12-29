# SkillGate as an MCP server

Your coding agent calls SkillGate itself. You answer a few questions, and the work starts with your answers and the right skill. Nothing to copy or paste.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run this once:

```bash
uvx --from "skillgate[mcp] @ https://github.com/Ayush1222222/skillgate/archive/refs/heads/main.zip" skillgate --help
```

It downloads SkillGate and about 30 small packages, 13 to 47 seconds in our tests. Without it, the first start can fail, because Claude Code waits only 30 seconds. Later starts took 2 seconds.

Then paste this ([mcp.json](mcp.json)) into your tool's MCP file. If the file already lists other servers, add only the `"skillgate"` part.

```json
{
  "mcpServers": {
    "skillgate": {
      "command": "uvx",
      "args": [
        "--from",
        "skillgate[mcp] @ https://github.com/Ayush1222222/skillgate/archive/refs/heads/main.zip",
        "skillgate",
        "mcp"
      ]
    }
  }
}
```

| Tool | File |
|---|---|
| Claude Code | `.mcp.json` in the project folder |
| Cursor | `~/.cursor/mcp.json`, or `.cursor/mcp.json` for one project |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` |
| Claude Desktop | `%APPDATA%\Claude\claude_desktop_config.json`, on a Mac `~/Library/Application Support/Claude/claude_desktop_config.json` |
| VS Code with Copilot | `.mcp.json` in the workspace, or `~/.copilot/mcp-config.json` |

Or by command, for all your projects:

```bash
claude mcp add --scope user skillgate -- uvx --from "skillgate[mcp] @ https://github.com/Ayush1222222/skillgate/archive/refs/heads/main.zip" skillgate mcp
codex mcp add skillgate -- uvx --from "skillgate[mcp] @ https://github.com/Ayush1222222/skillgate/archive/refs/heads/main.zip" skillgate mcp
agy mcp add skillgate -- uvx --from "skillgate[mcp] @ https://github.com/Ayush1222222/skillgate/archive/refs/heads/main.zip" skillgate mcp
```

Then start a new session.

- We tried Claude Code and a plain MCP client. The files and commands for the others come from their documentation. Tell us what breaks.
- **Update:** `uv cache clean skillgate`, run the download command again, then start a new session. This runs the newest version on `main`. To stay on one version, replace `refs/heads/main` with a commit id.
- **Remove:** delete the entry, or run `claude mcp remove --scope user skillgate`.
- **"uvx not found":** close and reopen the tool after installing uv, or write the full path to `uvx` as the command.

**From a clone,** if you want to change SkillGate or use its website and hooks too:

```bash
.venv/bin/pip install -e ".[mcp]"             # Windows: .venv\Scripts\pip install -e ".[mcp]"
claude mcp add --scope user skillgate -- /full/path/to/skillgate/.venv/bin/skillgate mcp
```

On Windows the last part is `C:\full\path\to\skillgate\.venv\Scripts\skillgate.exe mcp`.

## What happens

| Step | Tool | Who decides |
|---|---|---|
| 1 | `skillgate_start` gets your request word for word. A tiny edit ends here: no questions, no skill. Otherwise it returns up to five skills that could fit | Code. No model, nothing leaves your computer |
| 2 | `skillgate_ask` asks the fixed questions, up to three extra ones, and where the skill should come from | The questions are fixed by code. The agent picks the best skill from the short list and may add questions |
| 3 | `skillgate_finish` gives the agent your request, your answers and the skill's text | Code. **It refuses while a question is open** |

The fixed questions:

| Kind of job | Always asked |
|---|---|
| Something new | Who uses it and whether several do at once, how often it runs, what should happen when it stops halfway, and how it should look if it is visual |
| A change | What must stay as it is, and how to show that it works |
| Every job | Which skill: SkillGate's own, one from GitHub, one from a repo you name, or none |

A question is skipped only when your request already answers it. The agent must quote your words, and code checks that they are really there.

The agent asks you in the chat. It is told never to answer for you, but **code can't check that**. With `SKILLGATE_FORMS=on` you answer in a form instead, and the agent can't touch it. That needs a client that shows forms. Some programs around Claude Code never answer one, and then the call hangs, so forms are off by default.

**Use the MCP server or `skillgate install` in a project, not both.** The installed hooks load a skill for each prompt without asking, so nothing is locked until you have answered.

## Skills from GitHub

SkillGate searches GitHub only after you choose it. The question shows the exact words that will be sent, five at most. You then see up to six skills with their repo, stars and licence, and choose one or none.

To read GitHub with crawl4ai (Apache 2.0, about 0.6 GB), write `skillgate[mcp,github]` in place of `skillgate[mcp]`. In a clone, run `pip install -e ".[github]"`. It is optional.

```bash
skillgate find react performance          # the same search from the terminal
skillgate find pdf forms --repo anthropics/skills
```

[crawl4ai](https://github.com/unclecode/crawl4ai) runs in its plain mode, without a browser, in a process of its own. Without it, Python reads the same pages and finds the same skills. GitHub allows 60 lookups an hour without an account. Answers are kept for a day.

**A skill from GitHub is a stranger's text.** Known tricks are cut out of it, and the agent is told to treat it as advice, but neither is a guarantee. Files next to the skill are never downloaded. "No standard licence" means that you may not have the right to reuse it.

## Use your own key and model

Without settings, the agent you already use does the thinking. That needs no extra key and worked best in our test. It uses your normal plan or credit. To use another model for picking the skill and writing the extra questions, put this in `~/.skillgate/.env`, or in the `.env` of your clone:

```bash
SKILLGATE_PROVIDER=openrouter     # or openai, anthropic, groq, gemini, mistral, deepseek, ollama, claude-code
SKILLGATE_MODEL=the-model-name    # never chosen for you when it costs money
SKILLGATE_API_KEY=your-key        # not needed for ollama and claude-code
```

Or give them to the MCP client, which then stores the key in its own settings file:

```json
{
  "mcpServers": {
    "skillgate": {
      "command": "uvx",
      "args": [
        "--from",
        "skillgate[mcp] @ https://github.com/Ayush1222222/skillgate/archive/refs/heads/main.zip",
        "skillgate",
        "mcp"
      ],
      "env": {
        "SKILLGATE_PROVIDER": "openrouter",
        "SKILLGATE_MODEL": "the-model-name",
        "SKILLGATE_API_KEY": "your-key"
      }
    }
  }
}
```

- The key is sent only to the service you named, in a header. The agent never sees it, and it is not in answers, errors or logs. Don't type it into the chat.
- That service gets your request and the short list of skills. It is asked once for each job, with one more try if its answer can't be used.
- A key that happens to be in your environment is never used unless you set `SKILLGATE_PROVIDER`.
- If the model fails, the agent's own choice is used and you are told why.
- Another service with the OpenAI protocol: `SKILLGATE_PROVIDER=openai` and `SKILLGATE_BASE_URL`.

The services were tested against stand-ins. We checked that each address exists, but we have not paid for a real call.

## Measured

60 new messages, written by another AI (Google Antigravity) after the code was finished: 30 real jobs and 30 that need nothing.

| Who chooses | Right skill for a real job | Needless skill |
|---|---|---|
| Router alone, before | 25 of 30 | 8 of 30 |
| Router alone, now | 25 of 30 | 6 of 30 |
| Claude Sonnet, from the router's short list | **30 of 30** | **0 of 30** |

This was simulated: Sonnet got the server's real instructions and ten messages in one call. Real use is one at a time. An earlier wording of the instructions got 29 and 0. It was changed because of a real chat, not because of these messages. One run each, and a model wrote the messages and labels. In real chats Sonnet sometimes chose worse: for "checkout charges people twice" it suggested a test-writing skill. Whether the MCP server leads to better programs has not been measured.
