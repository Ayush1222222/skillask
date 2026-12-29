# Results, 29 December 2026

## Do skills beat a plain prompt?

150 counted pages and apps by Claude Haiku: 10 options, 15 each (9 simple web pages, 6 working apps).
These are the computer checks only. Your taste votes come next and are kept separate.

| Option | Passed all 12 page checks | Apps that fully work | Hit the 2-minute limit | Slop signs per page (counted, not scored) |
|---|---|---|---|---|
| Strong skill (mine) | 14 of 15 | 6 of 6 | 0 | 2.3 |
| Hallmark (GitHub) | 13 of 15 | 5 of 6 | 0 | 1.4 |
| Taste (GitHub) | 12 of 15 | 5 of 6 | 0 | 1.3 |
| Agent (strong skill, then looks and fixes) | 10 of 15 | 5 of 6 | 1 | 2.9 |
| UI UX Pro Max (GitHub) | 8 of 15 | 4 of 6 | 0 | 3.1 |
| Impeccable (GitHub) | 8 of 15 | 6 of 6 | 1 | 3.0 |
| Anthropic's frontend-design | 7 of 15 | 5 of 6 | 0 | 0.6 |
| Larger prompt | 5 of 15 | 6 of 6 | 0 | 1.8 |
| **Simple prompt** | **4 of 15** | **6 of 6** | 0 | 3.1 |
| Weak skill | 3 of 15 | 4 of 6 | 2 | 7.3 |

- **A good skill gives cleaner pages.** The gap between the simple prompt and the top three is large. Most of it is one thing: text that is too pale to read easily.
- **The app tasks can't show whether skills help.** The plain prompt already got all 6 working, so nothing could beat it. A harder booking task didn't fit your 2-minute limit.
- **A bad skill is not better than no skill.** It was slower than the plain prompt, and showed the most signs of slop.
- **The agent was not worth it here:** about 1.7 times the cost of the strong skill and no better on these checks.

### Read this before quoting it
- I wrote the strong skill and the checks, and improved that skill on a practice page. That favours it. Hallmark and Taste are the fairer evidence that skills help.
- Four GitHub skills ran as text only, without their scripts, which holds them back.
- One small model, six projects. Only large gaps mean anything.
- The first booking task was too big for your 2-minute limit (9 of 10 failed), so I replaced it for every option. Taste was the only option that finished the old task in time, so replacing it removed a result in Taste's favour. Those runs aren't counted here. All changes are in DEVIATIONS.md.
- Slop signs are things like gradient text, emoji icons and rows of identical cards. Several skills list these signs themselves, so they aren't part of the score.
- Invented numbers were counted too, but aren't ranked: nearly all were harmless, like sample invoice amounts.

## SkillGate: wrong skill picks

Tested in a separate copy, `<local>`. Your own folder is untouched.
Hidden exam: 22 messages that need a skill, 38 that don't. Haiku wrote them.

| Version | Wrongly picked a skill | Right skill found |
|---|---|---|
| What your hook runs now | 8 of 38 | 21 of 22 |
| Same, with my fix | 2 of 38 | 21 of 22 |
| Your v2 with its local models | 1 of 38 | 22 of 22 |
| v2 with my fix | 1 of 38 | 21 of 22 |

- **Your v2 is the best version, but it is not switched on.** Its libraries are missing from the project's environment. It runs on this PC, sends nothing out, and takes about 0.24 seconds per message once loaded.
- My fix ignores automatic notices, and needs more than one passing word before it picks a skill for a longer message. On your own 12 logged messages it cut wrong picks from 8 to 2. I had seen those messages while fixing it.
- On v2, the fix's gain is the notices. It also lost one real request in the exam, so that part needs care.
- Tests: 679 pass. One v2 test fails (`test_bg_stats_handles_small_and_large_pools`), and it failed before my change too.

## Money
- Everything ran on a Claude plan.

## Selling it
"We have skills" is weak: good ones are free on GitHub. "We tested which skills work and pick the right one, or none" is stronger, and these results support it a little. Two proofs are missing: whether people prefer the pages, which your votes start to answer, and whether SkillGate's own picks lead to better finished work. Here I attached the skills by hand.

## Update: v2 is switched on
v2 and the fix are now in `<local>`. The list of extra ignored words was left out, because it caused v2's one lost request. Rerun on the same exam (no longer hidden, so this is a check and not fresh proof): v2 1 wrong pick of 38 and 22 of 22 found; word-matching mode 3 of 38 and 21 of 22.

## Your votes (58 pages, scored 1 to 5 without knowing what made them)

| Option | Your average | 4s and 5s |
|---|---|---|
| "Weak" skill | 4.6 | 4 of 5 (made no page for the 6th project) |
| Agent | 3.6 | 4 of 5 (made no page for the 6th project) |
| Strong skill | 3.3 | 1 of 6 |
| UI UX Pro Max | 3.0 | 3 of 6 |
| Simple prompt | 2.7 | 1 of 6 |
| Impeccable | 2.7 | 1 of 6 |
| Larger prompt, Hallmark, Anthropic | 2.3 | 0 of 6 each |
| Taste | 2.2 | 0 of 6 |

- The skill labelled weak in the plan won. It beat the simple prompt on all 5 projects where both made a page. The label was my assumption, and for looks it was wrong.
- Votes did not follow the computer checks (correlation -0.14). They went up with slop signs (+0.41).
- One voter, one page per option and project, no repeats. Only the winner stands out; the order below it is not reliable.
- The winner has real faults: made-up customer reviews on its websites, more pale text, and 2 of 6 app runs over the time limit. The computer checks do not look for made-up reviews.
