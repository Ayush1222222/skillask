# Test of the asking brain. Written before the brain's instructions.

- **Ways:** `brain` (our thinking steps), `plain` (the same Sonnet, told to ask questions if needed), `none` (no questions).
  All get the same request, files, list of skills and at most 3 rounds of 4 questions.
- **Users:** 7 vague requests with 2 opposite users each, and 3 complete requests. A pretend user (Haiku) only tells what is asked.
- **Scores:** hidden needs that the final brief gets right; questions asked; questions the user had no answer to; the skill chosen, where one clearly fits.
  A judge (Sonnet) checks each need against the brief and doesn't know which way made it.
- **The brain wins** if it gets at least 10 points more of the needs right than `plain`, or as many (within 3 points) with at least a quarter fewer questions,
  AND asks at most 1 question on average for complete requests. If not, it is simplified.
- Practice requests (DEV) may be used to improve it. The test requests are run once, after the brain is locked.
- Everything runs on the Claude plan. No API key reaches these calls.

# Added after the first test (29 December), before any run below: can it be cheaper?
The brain did not win (88% against 89% for `plain`, similar number of questions, about twice the price), so it was simplified as the rule says.
- `short` = the new short instructions with Sonnet, at most 2 rounds. `small` = the same with Haiku. 2 runs per person, same requests, pretend users and judge.
- **`short` stays** if its needs-right is within 3 points of `plain` or better, and it asks at most 1 question on average on complete requests.
- **Haiku replaces Sonnet** only if it is within 3 points of `short` on needs right, has no more needs wrong, picks the right skill at most once less, and also asks at most 1 question on complete requests.
- Weak spot: `plain` and `brain` were run earlier, and the 2-round limit came from these same requests. A close result is a hint, not proof.
- Nothing is changed and tried again on these requests after this run.
