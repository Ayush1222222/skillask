# Using SkillAsk

The [README](../README.md) covers the install. The MCP server has [its own page](MCP.md).

## The app

For Windows 10 (version 1809) or 11, 64-bit. Say what you want built, answer its questions, and send one message to Claude, or copy it to another coding agent.

- **First start.** It asks, then downloads Qwen 3.5 4B (2.7 GB) from Hugging Face. You can pause. The file is used only if its checksum is right.
- **Speed.** It uses an NVIDIA, Radeon RX or Pro, or Arc graphics card with at least 4 GB. On an RTX 4050 laptop the first question took about 7 seconds, the next ones 2, and writing a skill about 10. Otherwise it uses half of the processor: on the same laptop the first question then took about 46 seconds, tried once. It leaves small built-in graphics chips alone, because one hung on us.
- **Your own key instead of Qwen.** Under *Brain*, choose OpenAI, Anthropic, Google Gemini, OpenRouter, Groq, Mistral or DeepSeek, paste your key and pick a model. Then nothing has to be downloaded, and your request and answers go to that service, which charges you. SkillAsk never picks a paid model for you. Windows encrypts the key for your account, in `%LOCALAPPDATA%\SkillAsk\brain.json`, and *Remove my key* deletes it. We tried this with stand-ins that follow each service's documentation, not with a paid call.
- **Or sign in, without a key to paste.** Under *Brain*, *OpenRouter*, press *Sign in with OpenRouter*. Your browser opens, you approve, and you come back to pick a model. OpenRouter's page suggests a limit of $5 for this key, which you can change there. SkillAsk never sees your password. *Remove my key* deletes the key from this computer. To cancel it for good, delete it at [OpenRouter](https://openrouter.ai/settings/keys) too. Tried with a stand-in, not with a real account.
- **Memory.** Qwen takes about 3 GB of graphics memory. It leaves after ten quiet minutes and when you close the window.
- **Send to Claude.** The button opens a new Claude Code session in the Claude app with the message filled in. It never sends it: choose your project folder, read the message and press Enter. It replaces a message you had typed there and not sent. Without the Claude app it opens Claude Code in a terminal, if you have used that before. A message too long for a link (about 14,000 characters, or 5,000 for the terminal) isn't filled in: press Ctrl+V, because the button also copies it. You need a Claude plan that includes Claude Code.
- **You have the last word.** Every answer can be your own words or "Let the agent decide this". You can stop the questions, take another skill, or search GitHub.
- **A skill that a model wrote is not tested.** Read it first. In one of our tries Qwen turned a wish for reminders into a rule nobody had asked for.
- **Earlier jobs** are in `%LOCALAPPDATA%\SkillAsk\jobs.json`, at most 200. *Delete all* removes them. Uninstalling asks whether to delete them, Qwen and your keys.
- **On another computer without internet:** use `SkillAsk-no-installer.zip` and put `Qwen3.5-4B-Q4_K_M.gguf` in a folder `models` next to `SkillAsk.exe`.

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
- `skillask think` and the app are not in it. The app has its own list.

## Options

- **Your own key:** OpenAI, Anthropic, OpenRouter, Groq, Gemini, Mistral or DeepSeek, or your Claude Code sign-in. Your request then goes to that service and may cost money or use your plan. Tested against stand-ins, not with a real paid call. [How to set it](MCP.md#use-your-own-key-and-model)
- **A local model:** You don't need one for the MCP server, because your agent writes the questions. The terminal command `skillask think` and `skillask serve` have no agent, so they need a model. Ollama, LM Studio, Jan, llama.cpp and vLLM are found by themselves. Only Ollama was tried for real. [All settings](../.env.example)
- **Skills from GitHub:** [how the search works, and what is sent](MCP.md#skills-from-github)

Settings go in the `"env"` part of the JSON or in `~/.skillask/.env`. In a clone, they go in its `.env`.

## In the terminal

In a [clone](#the-apps-pages-in-your-browser), run `source .venv/bin/activate` first, on Windows `.venv\Scripts\activate`.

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

<a name="the-website-on-your-computer"></a>

## The app's pages in your browser

On Mac, Linux, or with another model, run the same pages from a clone. You need Git and [Python 3.11 or newer](https://www.python.org/downloads/):

```bash
git clone https://github.com/Ayush1222222/skillask
cd skillask
python -m venv .venv
.venv/bin/pip install -e .      # Windows: .venv\Scripts\pip install -e .
.venv/bin/skillask serve       # Windows: .venv\Scripts\skillask serve
```

Open http://127.0.0.1:8765. For the model, install [Ollama](https://ollama.com/download) and run `ollama pull qwen3.5:4b` (3.3 GB, free).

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
