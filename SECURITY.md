# Security

## Report a problem

Use "Report a vulnerability" on the repository's Security tab. If it isn't there, open an issue that asks for a private contact and gives no details. This is an early project by volunteers, so there is no promised reply time. Only the newest version gets fixes.

## What `skillgate serve` does

It is made for one person on their own computer. It has no sign-in, so don't put it behind a proxy or a tunnel.

| Risk | What stops it |
|---|---|
| Someone on the network | It listens on 127.0.0.1 only. There is no setting to change that |
| A website that points its own name at your computer (DNS rebinding) | The `Host` must be `127.0.0.1` or `localhost` with the right port |
| Another website that calls the API | `Origin` and `Sec-Fetch-Site` are checked, only `application/json` is accepted, and no other site is ever given permission |
| A page that makes the server fetch an address or read a file | Unknown fields are refused. The model, address, key and files come only from the person who starts the server |
| Reading other files through the address | Only a fixed list of site files is served |
| Harmful text from a model | It is checked, shortened, and shown as text. The page's security policy blocks scripts from elsewhere |
| Too much work | Bodies up to 64 KB, 10 seconds to send one, 2 model calls and 32 connections at a time, a time limit for each model call |
| Details in errors | Callers get a short sentence. The terminal shows only the type of an unexpected error |

**Not covered:** other programs that run on your computer can use the API, just as they can use Ollama. If a paid provider is set, they can spend its credit.

## Keys and your text

- Keys come from the environment or `.env`. They are sent only in a header to the provider they belong to, and never over unprotected `http` to another computer.
- `SKILLGATE_API_KEY` goes only to `SKILLGATE_BASE_URL`.
- The server and `skillgate think` don't store your request. `think` remembers answers about taste (look and style) in the log folder, to ask less next time.
- With a remote provider your request, your answers and a short summary of the files in the folder are sent to it. The web page sends no file summary.

## Skills

A skill is text that a coding agent will follow. Some patterns of hidden instructions are removed, but that is a safety net and not a guarantee. Read a skill before you add it.
