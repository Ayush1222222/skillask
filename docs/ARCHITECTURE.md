# Architecture

SkillGate has two parts that work alone. The **asking step** uses a language model to ask what a request left out. The **router** picks a skill for a prompt without a model. Python 3.11, standard library and PyYAML.

```mermaid
flowchart LR
  person([You])
  subgraph pc[Your computer]
    page[Page in the browser]
    cli[skillgate think]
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
  person -- copies the message --> agent
  hooks --> router
  agent -. "if installed" .-> hooks
```

## Parts

| File | Job |
|---|---|
| `src/skillgate/brain.py` | One round of asking: builds the prompt, checks the answer, writes the final message |
| `src/skillgate/providers.py` | Finds local models, reads the settings, talks to each kind of server |
| `src/skillgate/web.py` | The website and the JSON API |
| `src/skillgate/brain_cli.py`, `cli.py`, `doctor.py` | The commands |
| `src/skillgate/catalogue.json` | The skills the asking step can name |
| `src/skillgate/mcp_server.py` | The tools for coding agents. See [MCP.md](MCP.md) |
| `src/skillgate/gate.py`, `must_ask.py` | The order of a job, and the questions that are always asked |
| `src/skillgate/shortlist.py` | The few skills worth considering, from the router |
| `src/skillgate/github_skills.py`, `_crawl.py` | Searches GitHub for skills, with crawl4ai if it is installed |
| `src/router/` | Picks a skill from `registry/skills/` |
| `src/skillgate/hooks.py`, `verifier.py`, `installer.py`, `.claude/hooks/` | Claude Code: load the skill, check the written files |
| `src/skillgate/daemon.py` | Optional: keeps the router loaded for the hooks |
| `site/` | The website. Source in `site/build/` |

## One request

1. You send a request, from the page or the terminal.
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
| Browser page | `web.py` | None. Address, origin, type, size and every field are checked. A page can't name a model, address, key or file |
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
| `skillgate mcp` without `SKILLGATE_PROVIDER` | Nothing by SkillGate. Your agent sees the chat, as always | |
| GitHub search, if you choose it | Up to five words | GitHub |
| `openai` with another address, any named service, `claude-code` | Your request, answers, remembered taste, the skill list, and from the terminal a short summary of the folder's files | The service you set |
| `skillgate route` and the hooks | Nothing by default. `SKILLGATE_RERANKER` and `SKILLGATE_EMBEDDINGS` can send prompt text if you set them to a remote service | The service you set |
| `POST /api/route` | Nothing, whatever `.env` says | |

If the address is another computer in your network, that counts as leaving, and SkillGate says so.

## Choices worth knowing

- **No SDKs.** Three small HTTP formats don't justify three dependencies. The cost: we follow API changes by hand.
- **Real time limit.** A slow server that sends a byte now and then would never reach a normal timeout, so a second thread closes the connection when time is up or you stop.
- **Retry only the connection.** A request whose connection broke is not sent again, because it could cost twice. One round can still make up to 4 paid calls: the first try, one repair of an unusable answer, and each again if the server doesn't know the form.
- **`skillgate serve` used to be the router daemon.** That is `skillgate daemon` now. The old flags still work, because a frozen benchmark uses them.
