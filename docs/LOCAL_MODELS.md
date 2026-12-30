# Small local models: a first try

29 December 2026. A short trial, not a benchmark. It shows whether the asking step works with a small model, not whether the questions lead to better programs.

**The paper's asking results were obtained with Claude Sonnet, not with these models. They don't carry over.**

## Suggestion since 30 December 2026

`qwen3.5:4b` (3.3 GB, Apache 2.0), the model that the app has inside, for the [new way of asking](ARCHITECTURE.md#how-the-model-decides). In a short try on six unusual requests, such as a seating plan and duplicate bones in a museum archive, it asked usable questions about the person's own situation. `qwen3.5:2b` more often asked about parts and devices, or repeated itself. On an RTX 4050 laptop the next question took about 1.5 to 3 seconds. We read the questions ourselves; nobody measured whether they lead to better programs.

The rest of this page is about the older way of asking and older models.

## Suggestion for the older way

`qwen3:1.7b`. It asked about daily use far more often than the other one, and left both complete requests alone. Its skill picks can't be trusted, and it sometimes asks nothing when it should.

If your computer can run a larger model, try it. We could not: this one had about 0.6 GB of memory free.

## Setup

Laptop with Windows 11, 16 GB of memory, Intel integrated graphics, Ollama 0.40. One round per request, thinking off, temperature 0, answers held to a form (JSON schema).

| Model | Download | License |
|---|---|---|
| `qwen3:1.7b` | 1.4 GB | Apache 2.0 |
| `granite4:1b-h` | 1.6 GB | Apache 2.0 |

Seven requests: five vague, two complete. "Daily use" means that it asked who uses it or how often. Every answer could be used.

## Results

| Request | qwen3, terminal | qwen3, web API | granite4, terminal |
|---|---|---|---|
| "Write stock.py for our shop." (the website's example) | 4 questions, daily use, 6.2 s | **nothing asked**, 2.3 s | 3 questions, not daily use, 13.7 s |
| "keep track of the stock in my shop" | 4, how often, 5.6 s | 4, daily use, 4.4 s | 4, not daily use, 5.8 s |
| A website for a bakery | 4, daily use, 5.3 s | 4, daily use, 4.2 s | 4, not daily use, 6.1 s |
| Clean a customer list and send it weekly | 4, daily use, 5.8 s | 4, how often, 5.4 s | 3, daily use, 27.0 s |
| A booking app for a tennis club | 4, daily use, 5.9 s | 4, daily use, 4.5 s | 3, daily use, 5.0 s |
| Complete: rename one function | none, right, 3.8 s | none, right, 2.4 s | none, right, 2.8 s |
| Complete: write `is_leap`, fully described | none, right, 2.9 s | none, right, 2.9 s | **4 needless questions**, 7.7 s |

The model was already loaded for the qwen3 runs. The first call after a cold start took 61 seconds with qwen3 and 39 seconds with granite4, in an earlier run. Terminal times include starting the program. The terminal also told the model that the folder is empty, and the web API says nothing about files.

**Repeats.** qwen3 got the two stock requests 8 more times each through the web API. "Write stock.py for our shop." got 4 questions 7 times and none once. "keep track of the stock in my shop" got 4 questions all 8 times. In all, qwen3 asked nothing about the vaguest request in 2 of 10 runs.

## What was weak

- **Skills.** qwen3 picked `frontend-ui-engineering` for almost everything, even for renaming a function. Don't follow its pick without looking. `skillask route` picks without a model and was tested much more.
- **Formula.** Our instructions tell local models to ask about people, frequency, devices and what must not go wrong. qwen3 follows that nearly word for word, so its questions sound alike.
- **Options.** Some are poor: granite4 offered "Bakery Name" and "Bakery Name 2" as the bakery's name.
- **Seen before.** We changed the instructions for local models while looking at these same requests. Expect worse results on yours.

## Not tried

Larger models, thinking on, languages other than English, second rounds beyond a few by hand, LM Studio, Jan, llama.cpp, vLLM, and every cloud service.
