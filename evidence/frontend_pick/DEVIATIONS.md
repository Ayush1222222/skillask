# Changes after the plan was fixed

Written before any page was graded and before any vote.

1. **Voting is quicker.** The 1 to 5 score for one page at a time is replaced by one screen per project with all versions side by side: "I'd use this", "Slop", or skip. No repeats are shown, so how steady the votes are is not measured. Reason: the user asked for easier rating.
2. **A complex phase was added:** three working apps (trip costs, kitchen orders, class booking), the same 10 options and settings, graded with the same 12 page checks plus 31 click tests (10, 11 and 10). The click tests passed on three reference apps and caught 32 of 32 planted faults before any app was made by a model.
3. **run.py changed while the main run was in progress** (complex phase, backup key). The running process had already loaded the old version, and no page-making setting changed.
4. **Time limit.** The plan stands: a run that hits 120 seconds counts as a failure of its option, even if it left a page. Some pages were made while other tests ran on the same PC, which may have slowed them; tables therefore also show the number of timeouts and the score with those pages counted normally.
5. **Order of the runs.** All options of a round ran mixed together in random order, so slow spells hit every option alike on average.

## After the first round of complex apps (30 runs)

6. **The first booking task was replaced.** 9 of 10 options hit the 120-second limit, which the user set, so the task measured the limit and not the options. A smaller booking task ("pottery": two steps, no discount code, 8 click tests) replaces it for all options. The dropped runs stay in results_complex.json, pages/dropped_booking and complex/old_booking, and in the spending total.
7. **The grader was steadied.** One app was failed on 4 click tests while the PC was busy and passed all 4 alone. A click test now counts as failed only if it fails again on a fresh page with more patience. The proof was repeated: 3 references pass twice, 33 of 33 planted faults caught.
8. **Second round:** 2 pages per option for each of the three apps.
9. **Checks on the grader after grading:** all 90 simple pages were graded twice with identical results. The four apps that failed most click tests were opened one by one; each crashes on its own script error.
10. **"Invented numbers" is not used to rank anything.** Read by hand, nearly all hits are harmless (clock marks on a timeline, sample invoice amounts in a mock-up).
11. **RULES_AUTO.md now describes the app tests.** It documents rules already in use; no rule or result changed.
12. **Voting went back to 1 to 5 scores,** still side by side per project. The user asked for it after opening some pages, because "use" or "slop" could not tell okay from great. The pages, their order and their hidden codes are unchanged, and no answer key was shown. Earlier picks are displayed but not converted into scores.
