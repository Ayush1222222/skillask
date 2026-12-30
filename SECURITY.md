# Security

## Report a problem

Use "Report a vulnerability" on the repository's Security tab. If it isn't there, open an issue that asks for a private contact and gives no details. This is an early project by volunteers, so there is no promised reply time. Only the newest version gets fixes.

## The app and `skillask serve`

The app is a window around the same small server that `skillask serve` starts, on a random port. It is made for one person on their own computer. It has no sign-in, so don't put it behind a proxy or a tunnel.

| Risk | What stops it |
|---|---|
| Someone on the network | It listens on 127.0.0.1 only. There is no setting to change that |
| A website that points its own name at your computer (DNS rebinding) | The `Host` must be `127.0.0.1` or `localhost` with the right port |
| Another website that calls the API | `Origin` and `Sec-Fetch-Site` are checked, only `application/json` is accepted, and no other site is ever given permission |
| A page that makes the server fetch an address or read a file | Unknown fields are refused. The address and files come only from the person who starts the server, and so do the model and key. In the app its window can also give a key, but only for one of seven services whose addresses are fixed in the code |
| Reading other files through the address | Only a fixed list of site files is served |
| Harmful text from a model | It is checked, shortened, and shown as text. The page's security policy blocks scripts from elsewhere |
| Too much work | Bodies up to 64 KB, 10 seconds to send one, 2 model calls and 32 connections at a time, a time limit for each model call |
| Details in errors | Callers get a short sentence. The terminal shows only the type of an unexpected error |

**Not covered:** other programs that run on your computer can use the API, just as they can use Ollama. If a paid provider is set, they can spend its credit.

## Keys and your text

- Keys come from the environment or `.env`. They are sent only in a header to the provider they belong to, and never over unprotected `http` to another computer.
- `SKILLASK_API_KEY` goes only to the service named in `SKILLASK_PROVIDER`, or to `SKILLASK_BASE_URL` if you set one. A provider named with `--provider` does not get it.
- The MCP server uses a key only when `SKILLASK_PROVIDER` names a service. The agent never sees the key.
- **A key typed into the app** is checked with its service, encrypted by Windows for your account (DPAPI) and kept in `%LOCALAPPDATA%\SkillAsk\brain.json`. The window never gets it back. A program that runs as you could still open it. The app ignores keys in the environment and in `.env`.
- The MCP server keeps a small record for `skillask used`: the first 80 characters of a request, the skills found and the one given. No answers and no skill text. It stays in `~/.skillask/logs`. `skillask used --clear` deletes it and `SKILLASK_HISTORY=off` stops it.
- The app keeps your finished jobs, with your answers, in `%LOCALAPPDATA%\SkillAsk\jobs.json` until you delete them there. `skillask serve` and `skillask think` don't store your request. `think` remembers answers about taste (look and style) in the log folder, to ask less next time.
- **Qwen in the app** runs in a second program, llama.cpp, on 127.0.0.1 with a random port and a random key for each start. It ends when the app ends. Its version is fixed and checked when the app is built, and the model is checked after its download.
- With Qwen, the app goes online for three things, each after you press a button: Qwen from Hugging Face, the text of a library skill from GitHub, and Search GitHub, which sends up to five words that you see first. A library skill is also fetched when it was chosen for your job. With your own key, your request and answers also go to the service you chose.
- The installer isn't signed. `SHA256SUMS.txt` in each release has the checksums, and GitHub builds it in the open from this repo.
- The website only presents SkillAsk. It has no form and sends nothing you type.
- Skills in the library that aren't SkillAsk's own were written by others. The message marks them, and tells your agent to treat them as advice only. We didn't read all of them.
- With a remote provider your request, your answers and a short summary of the files in the folder are sent to it. The web page sends no file summary.

## Skills

A skill is text that a coding agent will follow. Some patterns of hidden instructions are removed, but that is a safety net and not a guarantee. Read a skill before you add it.

**Skills from GitHub** (`skillask mcp`, `skillask find`):

- GitHub is contacted only after the person chose it, or typed `skillask find`. At most five plain words are sent. Words with a path, an address or an @ are dropped.
- Only `https://api.github.com` and `https://raw.githubusercontent.com` are opened, and redirects are not followed.
- Only `SKILL.md` files are read. Scripts next to them are never downloaded or run.
- crawl4ai runs in a separate process with a throwaway folder and without your keys in its environment.
- The text is still a stranger's. A cleverly worded skill can mislead an agent. Look at the source before you choose it.
- Unless `SKILLASK_FORMS=on`, nothing can prove that the answers came from you and not from the agent.
