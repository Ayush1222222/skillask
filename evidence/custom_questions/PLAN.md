# Do the custom questions lead to a better program? Fixed before any question was written

30 December 2026. One job, a tool library that lends tools. It is new: SkillAsk was never tried on it.

- **Three ways, four builds each:** `plain` (the request alone), `fixed` (plus the answers to the fixed questions), `custom` (plus the answers to the fixed questions and to the ones Claude wrote).
- **Questions:** four separate Claude Sonnet sessions use the real MCP server. `fixed` and `custom` number n use the same session.
- **The person is simulated.** They know the eight facts in `job.py`. A model that isn't told which question is fixed or custom, and sees them shuffled, says which facts each question asks for. Code then gives those facts word for word. Anything else gets "You decide".
- **Builder:** Claude Haiku, in an empty folder with `tools.csv`, no skill, no shell.
- **Grading:** eight hidden checks run by code in `grade.py`, proven on a good and a careless program. Two basics, two for daily life, four house rules.
- **The custom questions help** if `custom` passes at least 4 more of the 32 checks than `fixed`. They harm if it passes at least 4 fewer. Anything between is no clear difference.
- One job can only give a hint. We chose the facts ourselves, before seeing any question.
- Failed calls are run again. A finished build is never run again.
