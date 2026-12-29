# Hard reliability batch. Fixed before any run
- Seven jobs from daily life. The message says what must be true ("the laptop switches off", "three people at once"), not the technical trap.
- Hidden tests end the program at up to 16 or 24 disk steps, start five copies at once, lock files, and cut lines in half. Proven on 15 hand-written answers.
- The jobs were written to be hard for Haiku **without** any skill. No skill was looked at or tried on them.
- **Step 1:** no skill, 4 runs per job. A job stays if at least 2 of 4 miss something under "holds". Kept jobs are reported as "x of 7". No job is changed after this.
- **Step 2:** kept jobs, 6 new runs for each way: no skill, plain advice, our closest skill, GitHub's closest skill. The closest skills are named by Sonnet before step 2, from the message and the skill descriptions only.
- A skill **helps** on a job if at least 3 more of 6 runs are fully good than with no skill, and **harms** if at least 3 fewer. It is a gain from the skill only if it also beats plain advice.
- `addresses` from the first batch joins step 2 as the eighth job.
- Money: at most $1.60 for both steps.

# Notes after step 1
- `statement`: the message didn't say where all.csv goes, so the test now accepts the main folder or `exports`. Saved runs were graded again, nothing was rerun.
- `rename` ran out of time (120 s) in 3 of 3 runs, so it can't show anything about reliability. No more money goes into it.
- The limit of $0.50 stopped step 1 at 23 runs; the missing ones of the other jobs follow within the $1.60.

# Third part, fixed before any run: the improved brain on jobs it was not designed on
Why: on the first batch, leaving out the sentence about daily life took Haiku from 12 of 12 to 0 of 12 on three jobs, and the brain missed that sentence for `stock` ("one person at a time", it assumed).
The brain now must ask about daily life, and sees the first lines of the files the request names. That was written from the first batch only.
- Five jobs of this batch, without the sentences about daily life (`BARE`). Hidden tests unchanged.
- `bare-none`: 4 runs per job. A job goes on if at least 2 of 4 miss something under "holds".
- Then 4 runs each: `asked-sonnet` (brain asks, pretend user knows only those sentences, brief added, no skill), `bare-ours` and `bare-github` (closest skill of each library, named before any run).
- Each way **helps** on a job if at least 3 more of 4 runs are fully good than `bare-none`. The brain's change **works** if the sentence comes out in at least 8 of 10 conversations.
- Money: at most $1.50 for this part.
- **Changed before this part ran**, because of the first batch: the brain's own brief made the work worse there (it added options and safety modes nobody asked for; 4 of 4 time-outs on one job, no emails sent on another). So the builder now gets the message plus only what the person answered, word for word. `rename` and all old results stay as they are.
