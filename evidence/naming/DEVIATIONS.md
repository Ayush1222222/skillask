# Changes and events after the freeze
1. The app session ended after 100 of 144 counted runs. The runs that were cut off were never saved. The rest is run with the same frozen script, jobs and texts.
2. To let the script resume, a field charged_usd (the sum of the calls' cost) was added to the saved records. No result was changed or looked at.
3. The user asked for a check that no run sees earlier context and that the key uses the same model: isolation.py, three calls that are not counted.
4. Isolation result: a codeword given to one run, and saved to its memory, was unknown to a fresh run. Three calls, three sessions, three separate memory folders, no CLAUDE.md, no MCP servers. Model claude-haiku-5-5 on the key, the same as in every earlier run on the plan.
5. Noted before looking at any counted result: Claude opens the whole skill file, which also shows its rule list. The loaded text has only the body. So `name` can see the exact rules that mark 3 counts, and `load` can't. This favours `name` on real jobs and must be said with the result.
6. Scoring note: for the 3 plain-question projects "made" was always true in run.py, so only the 18 edits per way count. The answers were not kept or checked.
7. Verdict: marks 1, 2 and 4 met. Mark 3 says nothing (11 problems left with the loaded skill, 11 without), as the protocol foresaw.
