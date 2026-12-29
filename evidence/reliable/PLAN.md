# Reliability test: what is fixed before any run
- Six jobs, hidden tests, proven on 14 hand-written answers. Claude (Haiku) sees only the message and the files. It can't run code.
- The brain picked one skill per job from our library and one from GitHub, before any run (`picks.json`). Those picks stay.
- **Step 1:** no skill, 4 runs per job. A job stays if at least 2 of 4 runs miss something under "holds".
- **Step 2:** 6 new runs per kept job for each way: no skill, plain advice (a page of general advice), our skill, GitHub skill.
- A skill **helps** on a job if at least 3 more of 6 runs are fully good than without a skill, and **harms** if at least 3 fewer are. It counts as a skill gain only if it also beats plain advice.
- Runs with files opened outside the folder, or where the skill text did not arrive, don't count. Money: at most $1.50 for this test.

# Added after step 1 (5 of 6 jobs were right without a skill), before any run below
Step 1 stands: with only one job kept, the reliability group stops. The jobs are not made harder until a skill wins.
**New question:** does Claude do well because the message tells the situation? Four jobs, with the one sentence about the situation left out (`BARE`). The hidden tests stay the same, because the real situation is the same.
- `bare-none`: 4 runs per job. A job goes on if at least 2 of 4 miss something under "holds".
- On those jobs, 4 runs each: plain advice, our closest skill, GitHub's closest skill. Compared with `none` from step 1, where the situation was told.
- **Telling helps** on a job if it has at least 3 more of 4 fully good runs than `bare-none`. The same for each kind of skill.
- Separately, on the plan: does the asking brain bring that sentence out? With Sonnet and with Haiku.
- **Added before running:** the whole chain. The brain (Sonnet, then Haiku) asks about the short message, a pretend user knows only the one sentence, Haiku builds from message + brief, without a skill. 4 runs per job and model. Asking **helps** on a job if at least 3 more of 4 runs are fully good than `bare-none`.
- **Repair check, not proof:** `stock`, `deliveries` and `reminders` again with the improved brain, which was improved because of them. 4 runs each (`chain2.json`).
- `addresses`: step 2 with 6 new runs per way. GitHub's free pick was 'none', so its closest skill was named (before the runs).
- **Added before running:** `facts`: 6 runs with one line per file about its text format, found by a small program (`filefacts.py`), no skill. It helps if at least 3 more of 6 runs are fully good than without. Caution: this idea came from this job, so it is a first look, not proof.
