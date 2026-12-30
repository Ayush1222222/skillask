# Architecture

SkillAsk is an **MCP server** for the coding agent you already use. Its code asks the main questions, holds the skill back until they are answered, and passes on only your words. Your agent writes the extra questions and chooses the skill, so no second model is needed. The older parts also work alone: the **asking step** (`skillask think`, which needs a model) and the **router** (which needs none). Python 3.11, standard library and PyYAML.

## How the model decides

In the app and with `skillask serve`, a small model does the thinking. `mind.py` holds the order, `decide.py` holds what the model is asked.

```mermaid
flowchart LR
  R[Request] --> U[List the decisions<br>only the person can make]
  U --> Q[Ask about the<br>heaviest open one]
  Q --> A[Answer]
  A -->|it may open a<br>deeper decision| C{CF at least 0.8?}
  C -->|no| Q
  C -->|yes| L{Does a skill in the<br>library fit, 0.7 or more?}
  L -->|yes: route| M[Message for your agent]
  L -->|no: construct| W[Write a skill<br>from the answers] --> M
```

**CF = weight of the settled decisions / weight of all decisions.** The five first decisions weigh 4, 3, 2, 2 and 1. A decision that an answer opened weighs half of the one it came from, so CF falls when something new comes up. It goes two levels deep and asks at most eight questions. The code works CF out, because a small model that is asked how sure it is nearly always says "very". So CF says how much of what the model *found* is settled. It can't see what the model didn't think of.

**A small model calls almost anything a fit.** So it first names what the job makes and what the skill makes, and says whether that is the same kind of thing. If not, the fit can't be more than "only related".

**Services with a key get the same questions in another form.** Several refuse a form with counts in it ("exactly five"), so `providers.py` says the counts in words, repeats the form in the message, and asks for less when a service refuses. `decide.py` checks every answer, whoever gave it.

There is no list of kinds of jobs. `question_skill.md` adds hints only when the request names a job that it knows. Code sends a question back if it is about technology, repeats an earlier one or copies an example.

| Where | Model |
|---|---|
| The app | Qwen3.5 4B, 2.7 GB, with [llama.cpp](https://github.com/ggml-org/llama.cpp) inside the app. Or a model of OpenAI, Anthropic, Google Gemini, OpenRouter, Groq, Mistral or DeepSeek with your own key, chosen under *Brain* |
| `skillask serve` | Yours. Without a setting, `qwen3.5:4b` in Ollama |
| MCP server | Your coding agent, with the same method (`how_to_ask`) |

## One job through the MCP server

```mermaid
sequenceDiagram
  participant P as You
  participant A as Your agent
  participant S as SkillAsk (code)
  participant G as GitHub
  P->>A: a request
  A->>S: skillask_start
  S-->>A: short list of skills, the fixed questions
  Note over A: picks a skill, writes 1 to 3 questions
  A->>S: skillask_ask
  S-->>A: all questions, with options
  A->>P: asks them
  P-->>A: answers
  A->>S: skillask_finish
  S-->>A: still open? then the skill stays locked
  opt you chose GitHub
    S->>G: up to five words
    G-->>S: skills to choose from
  end
  S-->>A: your words and the skill
  A->>P: the work
```

1. **`skillask_start`** (`gate.py`, `shortlist.py`). A tiny request ends here, without questions. Otherwise the router makes a short list of skills.
2. **`skillask_ask`** (`must_ask.py`). For something new, code asks who uses it, how often it runs and what happens when it stops halfway, and how it should look if it can be seen. For a change: what must stay, and how to prove it works. A question is left out only if the agent quotes words that are really in your request. If the agent wrote no question of its own, it is sent back once.
3. **`skillask_finish`**. The skill and the final message stay locked until every question has an answer. Code can't check that the answers came from you.
4. **GitHub**, only if you chose it (`github_skills.py`). A skill is handed over after it was picked by name, with a warning that a stranger wrote it.

With `SKILLASK_PROVIDER` set, the model you named writes the extra questions and picks the skill instead of your agent.

## All parts

```mermaid
flowchart LR
  person([You])
  subgraph pc[Your computer]
    mcp[MCP server<br>mcp_server.py, gate.py]
    page[Page in the browser]
    cli[skillask think]
    web[web.py<br>127.0.0.1 only]
    brain[brain.py<br>questions, checks, message]
    prov[providers.py]
    router[router<br>no model, offline]
    hooks[Claude Code hooks]
    local[(Local model<br>Ollama, LM Studio, ...)]
    env[/.env/]
  end
  cloud[(Remote model<br>only if you set it)]
  agent([Your coding agent])

  agent <--> mcp
  mcp --> router
  mcp -. "own model, opt-in" .-> brain
  mcp -. "if you choose it" .-> github[(GitHub)]
  person --> page & cli
  page -- "request, answers, round" --> web
  web --> brain
  web --> router
  cli --> brain
  brain --> prov
  env --> prov
  prov --> local
  prov -. "opt-in" .-> cloud
  brain -- "your words only" --> person
  person -- sends or copies the message --> agent
  hooks --> router
  agent -. "if installed" .-> hooks
```

## Parts

| File | Job |
|---|---|
| `src/skillask/brain.py` | One round of asking: builds the prompt, checks the answer, writes the final message |
| `src/skillask/providers.py` | Finds local models, reads the settings, talks to each kind of server |
| `src/skillask/mind.py`, `decide.py`, `question_skill.md` | The order of thinking, and what the model is asked at each step |
| `src/skillask/library.py`, `library.json` | The 440 skills to choose from. `app/library.py` makes the list |
| `src/skillask/desktop.py`, `engine.py` | The app's window, and Qwen inside it |
| `src/skillask/to_claude.py` | *Send to Claude*: a link that opens Claude with the message filled in, never cut and never sent |
| `src/skillask/own_key.py` | Which brain the app uses, your keys, encrypted by Windows, and the sign-in at OpenRouter (OAuth with PKCE) |
| `src/skillask/app/` | The app's pages |
| `src/skillask/web.py`, `in_page.py` | The small server behind those pages, and the JSON API |
| `app/` | Builds the Windows app and its installer |
| `src/skillask/brain_cli.py`, `cli.py`, `doctor.py` | The commands |
| `src/skillask/catalogue.json` | The skills the asking step can name |
| `src/skillask/mcp_server.py` | The tools for coding agents. See [MCP.md](MCP.md) |
| `src/skillask/gate.py`, `must_ask.py` | The order of a job, and the questions that are always asked |
| `src/skillask/shortlist.py` | The few skills worth considering, from the router |
| `src/skillask/used.py`, `_used/` | The record of what was found and given, and the page that shows it |
| `src/skillask/github_skills.py`, `_crawl.py` | Searches GitHub for skills, with crawl4ai if it is installed |
| `src/router/` | Picks a skill from `registry/skills/` |
| `src/skillask/hooks.py`, `verifier.py`, `installer.py`, `.claude/hooks/` | Claude Code: load the skill, check the written files |
| `src/skillask/daemon.py` | Optional: keeps the router loaded for the hooks |
| `site/` | The website, which only presents SkillAsk. Source in `site/build/` |

## One request in the terminal (`skillask think`) or through `POST /api/think`

1. You send a request.
2. `providers.choose()` picks the model. With no settings it asks the usual ports on this computer, Ollama first. A remote model is used only if you named its provider.
3. With any model except Claude Code's, code helps: a tiny edit gets no questions, the first round holds the fixed questions and needs no model, and the model sees only the router's short list. A local model can't name a skill when the router finds none.
4. The model gets the request, your answers so far and the list of skills. It must answer in a fixed form. If the server can't enforce the form, the answer is searched for the JSON.
5. `brain.check()` drops questions without 2 to 4 different options and shortens long texts. If nothing usable is left, the model gets one more try, within the same time limit.
6. You answer. There are at most 2 rounds of 4 questions.
7. `for_claude()` joins your request and your answers. Your message holds nothing the model assumed. That is listed next to it, for you to read.

If any step fails, the result is `not_asked` with the reason, and your message is your request as you wrote it, with any answers you had given. Nothing switches to another provider by itself.

## Trust boundaries

| From | To | Trust |
|---|---|---|
| Browser page | `web.py` | None. Address, origin, type, size and every field are checked. A page can't name an address or a file. Only in the app can it give a key for one of seven known services and pick a model there, and it never gets a key back |
| Model | `brain.py` | None. Its answer is data: checked, shortened, shown as text, never run. A skill that isn't in the catalogue becomes `none` |
| `.env` and environment | `providers.py` | Full. Whoever can change them decides where your text goes |
| Other programs on this computer | `web.py` | They can use the API like you can |
| Agent | `mcp_server.py` | Partly. It chooses the skill and adds questions. It can't skip a fixed question without quoting the request, or get the skill before the answers |
| GitHub | `github_skills.py` | None. Two addresses only, size limits, text cleaned and labelled as a stranger's |
| Skill files | Your coding agent | Read them first. See [SECURITY.md](../SECURITY.md) |

## What leaves your computer

| Mode | What is sent | To |
|---|---|---|
| No settings | Nothing | |
| `ollama`, or `openai` with an address on this computer | Nothing, unless you name one of Ollama's cloud models yourself. The automatic choice skips them | |
| `skillask mcp` without `SKILLASK_PROVIDER` | Nothing by SkillAsk. Your agent sees the chat, as always | |
| GitHub search, if you choose it | Up to five words | GitHub |
| The app with Qwen | Nothing you type. It downloads Qwen once, and fetches the text of a library skill that was picked. If you press Search GitHub, up to five words that you see and can change | Hugging Face, GitHub |
| The app with your own key | Your request, your answers and the short list of skills | The service you chose |
| `openai` with another address, any named service, `claude-code` | Your request, answers, remembered taste, the skill list, and from the terminal a short summary of the folder's files | The service you set |
| `skillask route` and the hooks | Nothing by default. `SKILLASK_RERANKER` and `SKILLASK_EMBEDDINGS` can send prompt text if you set them to a remote service | The service you set |
| `POST /api/route` | Nothing, whatever `.env` says | |

If the address is another computer in your network, that counts as leaving, and SkillAsk says so.

## Choices worth knowing

- **No SDKs.** Three small HTTP formats don't justify three dependencies. The cost: we follow API changes by hand.
- **Real time limit.** A slow server that sends a byte now and then would never reach a normal timeout, so a second thread closes the connection when time is up or you stop.
- **Retry only the connection.** A request whose connection broke is not sent again, because it could cost twice. One round can still make up to 4 paid calls: the first try, one repair of an unusable answer, and each again if the server doesn't know the form.
- **`skillask serve` used to be the router daemon.** That is `skillask daemon` now. The old flags still work, because a frozen benchmark uses them.
