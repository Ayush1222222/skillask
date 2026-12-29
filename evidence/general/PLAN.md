# Do the three buckets work beyond websites?

Written before any scored run. Changes go in DEVIATIONS.md.

- **Question:** does "rate the task on three buckets first" help, by itself (A against B) or next to the matching skill (C against D)?
- **Options:** A no skill, B only the rating block, C the matching SkillGate skill, D that skill and the block. The block has the same words for every task.
- **Tasks:** `data` (clean a messy CSV and print a summary), `cli` (a spending tracker), `readme` (document a small program). One Claude Haiku call each, medium effort, 120 seconds, three repeats: 36 runs.
- **Liked:** the user's blind 1 to 5 score for "how clear and nice is this to use?". Nothing automatic stands in for it.
- **Works:** share of checks passed for things the request says.
- **Holds up:** share of checks passed for ordinary problems the request does not mention. Each check has a reason drawn from the request, written next to it in checks.py.
- A pilot of A decides only whether the tasks are hard enough. Pilot runs are thrown away, then everything is frozen.
- One run, no tuning afterwards. If the block's words change, new tasks are needed.
- The block goes into SkillGate only if B beats A or D beats C across the tasks, and only if the user agrees.
- This shows which instructions change what Haiku produces. It does not show what happens inside the model, and may not hold for other models.
