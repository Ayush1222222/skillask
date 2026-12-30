# Results

The numbers behind the README, with their limits. Everything we found, also what speaks against us, is in [findings](FINDINGS.md).

## The two shops

**Same request, 12 sales at once.** The left side is the worst of four programs built without the question. All four together counted 27 of 48 sales. The four built after asking counted 48 of 48.

This is one job, replayed once per program on one PC. The person answering was simulated, and we had improved the questions on this job. Claude Sonnet asked, before the MCP server existed.

## All tests

| We measured | Result | Limits |
|---|---|---|
| Programs that held up | **1 of 8 without asking, 7 of 8 with** | Two jobs, four simulated conversations. By our own rule it helped on one of the two. Claude Sonnet asked and Haiku built, no small local model |
| Checks passed with the MCP server's questions | **12 of 32** with the request alone, **18** with the fixed questions, **24** with your agent's own too | One new job, four programs each way, a simulated person. **No program passed all eight of its checks**; the best passed seven. [Details](../evidence/custom_questions/RESULTS.md) |
| Right skill chosen, given the MCP server's instructions | **30 of 30 jobs**, and none for 30 of 30 messages that need none | Simulated with Sonnet, one run, messages written by a model. An earlier wording got 29 and 30. The router alone: 25 and 24 |
| Right skill loaded by the Claude Code hooks | **16 of 16 runs**, against 1 of 16 for Claude Haiku alone | Small early test. On 160 new messages: the right skill for 68 of 80 jobs, a needless one for 13 of 80 others |
| Looks, with our bold style | **Better in 10 of 11 projects**, 1 tie | The project's author cast all the votes, and picked the style on the first five. The later six: 5 wins, 1 tie |
| Tests passed on everyday coding | **No gain**: 207 of 208 with a skill, 208 of 208 without | Haiku, 16 runs each way. Two tasks were weak: most or all of their tests pass before any work is done |

**What a missing answer does:** in the tool library test nobody told eight of the programs how long a loan lasts. All eight made up a number, 7 or 14 days. The right one was 21.

**Not measured:** whether the lock on the skill or the GitHub search leads to better programs, and questions from a small local model. Those were weaker in our [short trial](LOCAL_MODELS.md).

All results, also those against us: [findings](FINDINGS.md). Sources of the paper's numbers: [claims](../paper/CLAIMS.md).
