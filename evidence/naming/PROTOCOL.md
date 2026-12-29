# Name the skill or load it? Written before any counted run

**Question.** SkillGate now puts the whole skill text in front of Claude. Does it work as well to name the skill in one line and let Claude decide, and does that keep tiny jobs free of it?

**Ways.** `load`: the text SkillGate sends today (build_context). `name`: one line (build_hint), same wording as in the earlier 20 of 20 test. `none`: no SkillGate.
**Jobs.** 12 new small projects, 12 skills. Each has one real job for the skill and one tiny job on the same files (9 small edits, 3 plain questions). The files hold problems the skill would point out, so doing too much can show. 12 x 2 x 3 ways x 2 repeats = 144 runs, Claude Haiku, medium effort, 120 s limit, on the key. This test stops at $1.50.
**The right skill is always sent.** This tests delivery, not the router. The real router is run on the same 24 messages separately and only reported.
**SkillGate's rule checks are off in all ways,** because they would force the loaded way to fix exactly what is counted here. So this compares ways to send a skill, not the whole product.

## Counted
- Opened: a Read of the named skill's exact file. Also whether that came before the first edit.
- Real job: requested things done (fixed checks per job), and rule problems left (the skill's own rules). This says "follows the skill", not "is better".
- Tiny job: requested change made, and lines that differ from the file with only the requested change in it. For a question every changed line is extra.
- Time and cost.

## Pass marks, all needed
1. Named skill opened in at least 22 of 24 real runs.
2. Named skill opened in at most 4 of 24 tiny runs.
3. Real jobs: summed over two repeats, `name` leaves more rule problems than `load` in at most 3 of 12 projects, and does at least as many requested things minus 2.
4. Tiny jobs: `name` changes no more extra lines than `load` in total, and makes the requested change at least as often minus 1.

**If `none` already leaves as few rule problems as `load` (no more than 2 extra in total), mark 3 says nothing:** then Claude needed no skill, and we say so instead of "naming is as good".
**The old limit** (a line in at most 8 of 80 messages that need nothing) was for a line on top of loading. Here the line takes the place of the full text, so it can't appear more often than the text does now. The router will still show it on about 13 of 80 unneeded messages. What matters is whether Claude then leaves it alone, which is mark 2.

A pass does not switch anything on. Opening a skill file outside the project may make Claude Code ask for permission in normal use; these runs allow it beforehand. That has to be solved first.
Changes after the freeze go in DEVIATIONS.md. The wording is not changed after seeing counted results. Two trial projects, not counted, check the machinery first.
