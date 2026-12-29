# Three improvements, tested. Written before any message, task or run existed.

All model runs go through an API key.

## 1. Router: the small model may rank, but not block
- Exam: 160 new messages, 80 that need one skill (at least half of 12 words or fewer), 80 that need none (chat, work no skill covers, long rambling, and small questions that mention the skills' own topics).
- Written half by Haiku and half by Sonnet. Sonnet then labels every message without seeing the intended answer. Only messages where the label agrees are kept, so unclear ones drop out. Messages close to any earlier set are dropped. Nobody reads the exam before it is frozen; only totals are printed.
- The real `route()` runs with the real registry (31 skills), and with 300 and 3,000. The only difference is `CE_FLOOR`.
- **Pass, at each size:** more right skills loaded, paired two-sided sign test p < 0.05, and at most 2 more of the 80 messages that need nothing get a skill.

## 2. Middle level: one line that names a skill
- The zone is chosen on old messages only, then frozen before the exam runs.
- Behaviour test: 10 small projects with a request. Each gets one line naming the right skill, or one line naming a wrong one (the router's best other choice). Twice each, 40 runs, Haiku. Opened = Claude reads that skill's file.
- **Pass:** opened in at least 14 of 20 when right, at most 4 of 20 when wrong (the plan's 7 of 10 and 2 of 10).
- Also reported from the exam: how often a line appears when nothing is needed. If that is more than 8 of 80, the level is not turned on.

## 3. Checking sentence when a message lists steps
- Two new hard tasks of another kind than sensor and leaflets. Screening on separate data picks the two of three where goal only and steps together are least often all right or all wrong.
- Counted: 2 tasks, 6 new data sets each, three ways: goal, steps, steps + sentence. 36 runs, Haiku. The sentence arrives the way SkillGate would send it, as added context, not in the user's message.
- **Pass:** steps + sentence beats steps on more data sets than it loses, p < 0.05 or no losses with at least 4 wins; and its total is no lower than goal only.
- A detector decides when a message lists steps. It is written on made-up examples and checked on the exam: it may fire on at most 4 of 160.

What fails is written down and not turned on. Changes to this plan go in DEVIATIONS.md.
