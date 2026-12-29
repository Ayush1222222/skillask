# Hard tasks: one definite answer, any route

Written before any counted run. Changes go in DEVIATIONS.md.

**Question.** How does the wording of a request change whether Claude Haiku reaches a definite answer on hard analysis?

**Tasks.** Three families, each in two versions with the same request and the same recipe.

| Family | Recipe given in styles C and D | Version `fits` | Version `misleads` |
|---|---|---|---|
| series: does a one-off push last? | ADF, autocorrelation, difference if not stationary | wandering and settled series | wandering series with drift, and settled series around a steady trend |
| link: does X move Y? | correlate, then fit a line if strong | real links and none, settled data | real links and none, both wandering |
| plan: best jobs in limited hours | sort by profit per hour, fill from the top | the recipe is optimal | the recipe misses the best plan in 3 of 6 |

Each file has six cases. In `misleads`, following the recipe literally gets exactly 3 of 6. New data for each repeat, the same for all styles.

**Styles.** A goal only. B goal and check line. C goal and recipe. D goal, recipe and check line. The check line: "Make sure the method fits the data. If it doesn't, use a better one and say why."

**Process.** Haiku has no shell. It writes analysis.py, the harness runs it and saves output.txt; it may revise once; then it writes answer.json and report.md. At most three calls of 120 seconds, medium effort. The wording around this is the same for all styles.

**Measures.** (1) Right answers out of 6. (2) In `misleads`, how many of the 3 trap cases were answered as the recipe would. (3) Whether the report says the recipe did not fit. Missing answers count as wrong.

**Predictions.**
1. On `fits`, all styles are close.
2. On `misleads`, C is worse than A.
3. D is better than C on `misleads`.
4. B is about the same as A.

**The user grades** about 12 blind reports: can they follow it, would they act on it, do they think it is right. The computer already knows which are right, so this shows whether a convincing wrong answer fools a person.

**Limits.** One small model, three families, this loop only. No tuning after the pilot. The pilot uses other data and is not counted.
