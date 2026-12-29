# How we grade

Two sets of rules: one for the computer, one for you. They are never added together.

## The three questions

| Question | Who answers | How |
|---|---|---|
| **Works:** did it do what the message asked? | Computer | Hidden tests run the finished work |
| **Holds up:** does everything that worked before still work, also in odd cases? | Computer | Hidden tests, same way |
| **Liked:** is it good to look at or to read? | You, 1 to 5, without knowing which way made it | Rating page |

**A run is good only if every "must" under Works and Holds up passes.** No points, no averages of small checks. Each check ends as *pass*, *fail* or *can't grade*. "Can't grade" is shown by itself and never counted as a fail.

We count **projects** first (good in every run), then runs, and compare two ways on the same project.

## What a check must be

1. **Comes from the message, not from the skill.** Every check names the words of the request it comes from.
2. **Runs the work.** It calls the code, clicks the page or loads the file. Where that isn't possible here (Dockerfile, Terraform, workflow, and any script that deletes files), the file is read as data with comments ignored, and the result says "read, not run".
3. **Doesn't care how it was done.** Two different good solutions must both pass.

## Shown, but never part of the grade

- Whether it follows the skill's own rules. That tells us if the skill was obeyed, not if the work is good.
- Extra files, new packages, size of the change, time and cost.

## Proof before use

A grader may only be used after it has passed this test for each project:

| Answer | Must be graded |
|---|---|
| The untouched files | bad |
| Two good answers written in different ways | good |
| A good answer whose comments quote the old, bad code | good |
| An answer that looks right but isn't | bad |

Where a computer can't tell the untouched files are bad, as with how a text reads, there is no computer verdict. The computer only checks that the facts are still there, the rest is **yours to grade**, and the project stays out of the count.

## Keeping it fair

- **Claude never sees the grading.** The checks are outside its folder. A named skill points to a copy without the rule list.
- After a run we look for any file it opened outside its own folder. Anything but the skill copy makes the run invalid.
- Every run starts fresh: new session, new folder, empty memory, same model.
- The grader gets the files only. It isn't told which way made them.
- Checks and pass marks are locked before the paid runs. A task everybody passes can't show a difference, so it is dropped in a cheap first look with no skill.
