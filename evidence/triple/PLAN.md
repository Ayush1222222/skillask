# One skill for beauty, correctness and reliability

Written before any run. Nothing here is changed afterwards; changes go in DEVIATIONS.md.

- **Tasks:** `supper` and `tools` are used to choose. `ideas` is held back and only run once, for the chosen skill, `simple` and `bold`.
- **Options:** `simple` (no skill), `bold` (the skill the user scored highest, word for word), `strong`, and candidates from one round of the skill-maker. The best candidate also runs with and without its "rate the task first" line.
- **Model:** Claude Haiku, medium effort, 120 seconds per call, no commands. Three repeats per task and option.
- **Beauty** is only the user's blind 1 to 5 score. No automatic number stands in for it.
- **Correctness** is the share of feature tests passed. A run that made no app passes none.
- **Reliability** is the share of runs that finish in time AND pass every reliability test (many people at once, bad input, restart, server down, hostile text).
- **Choice before the vote:** the candidate with the most runs that pass everything; ties go to more tests passed, then to the shorter skill. The user's scores can overrule this.
- Three repeats are few. Differences of one or two runs are not a finding.
