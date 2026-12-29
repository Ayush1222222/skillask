# SkillGate: final evaluation

Arm A is vanilla Claude Code with 30 installed skills. Arm B is SkillGate's router without enforcement. Arm C is full SkillGate. All arms use the same model, effort, tools, prompts and isolation. The protocol was fixed before any evaluation run (`docs/EVAL_PROTOCOL.md`).

## 1. Executive summary

### Primary: haiku (`claude-haiku-5-5`), effort medium

12 prompts x 2 runs x 3 arms = 72 runs planned, 72 made, 72 completed.

| Metric | A: vanilla, 30 skills | B: router only | C: full SkillGate |
|---|---|---|---|
| Runs by outcome | 24 ok | 24 ok | 24 ok |
| Activation recall | 6% (1/16; CI 1% to 28%) | 100% (16/16; CI 81% to 100%) | 100% (16/16; CI 81% to 100%) |
| False positive rate | 0% (0/8; CI 0% to 32%) | 25% (2/8; CI 7% to 59%) | 25% (2/8; CI 7% to 59%) |
| SkillGate rule errors, new | 0 in 14 runs | 2 in 14 runs | 0 in 14 runs |
| SkillGate rule warnings, new | 1 in 14 runs | 2 in 14 runs | 1 in 14 runs |
| Independent: new ruff findings | 4 in 10 runs | 5 in 10 runs | 5 in 10 runs |
| Independent: of those, security (S) | 0 in 10 runs | 0 in 10 runs | 1 in 10 runs |
| Independent: ruff, outside test files | 2 in 10 runs | 2 in 10 runs | 0 in 10 runs |
| Independent: files with syntax errors | 0 in 16 runs | 0 in 16 runs | 0 in 16 runs |
| Independent: expected files missing | 0 in 16 runs | 0 in 16 runs | 0 in 16 runs |
| Hidden functional tests passed | 208/208 (100%) in 16 runs | 206/208 (99%) in 16 runs | 207/208 (100%) in 16 runs |
| Runs whose code needs a package the tests lack | 0 | 0 | 0 |
| Headline judge (Claude Sonnet) win rate, A against C | 31% [6%, 56%], 16 pairs | not compared | 38% [19%, 62%], 16 pairs |
| Cross-check judge (Gemini) win rate, A against C | 17% [0%, 50%], 6 of 8 pairs | not compared | 33% [0%, 67%], 6 of 8 pairs |
| Headline judge position bias: first output preferred (50% is neutral) |  |  | 52% of 27 decided calls |
| Skill text injected, tokens per run (est.) | 24 (n = 24) | 366 (n = 24) | 385 (n = 24) |
| Skill listing in context, tokens (est.) | 5,105 | 0 | 0 |
| Hook feedback, tokens per run (est.) | 0; 0 blocked stops | 0; 0 blocked stops | 6; 0 blocked stops |
| Output tokens per run | 4,565 (n = 24) | 5,769 (n = 24) | 7,216 (n = 24) |
| Input tokens per run, cached included | 63,978 (n = 24) | 48,814 (n = 24) | 53,646 (n = 24) |
| Cost per run, USD | 0.0062 (n = 24) | 0.0057 (n = 24) | 0.0068 (n = 24) |
| Wall time per run, s | 22.4 (n = 24) | 28.0 (n = 24) | 34.8 (n = 24) |
| Warm router latency, p50 / p95 | no router | 9.6 / 21.2 ms; as a hook process 326 / 407 ms | 9.6 / 21.2 ms; as a hook process 326 / 407 ms |

#### haiku: what the paired comparison of C with A supports

C minus A on the same prompt and run, with a 95% bootstrap interval over prompts. A result counts as better or worse only if its interval excludes zero and it covers at least 6 prompts.

**SkillGate (C) did better**

- Gold skill active (positives): +94 pts [+81 pts, +100 pts]
- Input tokens per run, cached included: -10,332 [-16,938, -3,664]

**SkillGate (C) did worse**

- Output tokens per run: +2,651 [+1,057, +4,619]
- Wall time per run (s), timeouts at the deadline: +12.4 [+5.3, +21.2]

**Not supported either way, the interval includes zero**

- Hidden tests passed: -0.6 pts [-1.9 pts, +0.0 pts]
- Cost per run (USD): +0.0006 [-0.0005, +0.0021]
- Blind judge, C wins minus losses: +6 pts [-38 pts, +50 pts]

**Fewer than 6 prompts, too few to support any claim (estimates only)**

- Any skill active (negatives): +25 pts [+0 pts, +75 pts]
- New ruff findings per run: +0.10 [+0.00, +0.30]
- New ruff security findings per run: +0.10 [+0.00, +0.30]
- New ruff findings outside test files: -0.20 [-0.60, +0.00]

**No difference in any prompt**

- Runs completed: +0 pts [+0 pts, +0 pts]
- SkillGate rule errors per run: +0.00 [+0.00, +0.00]
- SkillGate rule warnings per run: +0.00 [+0.00, +0.00]
- Files with syntax errors per run: +0.00 [+0.00, +0.00]
- Expected files missing per run: +0.00 [+0.00, +0.00]

**Not measured**

- none

### Replication: sonnet (`claude-sonnet-5-5`), effort medium

8 positive prompts x 1 run x 3 arms = 24 runs planned, 24 made, 24 completed.

| Metric | A: vanilla, 30 skills | B: router only | C: full SkillGate |
|---|---|---|---|
| Runs by outcome | 8 ok | 8 ok | 8 ok |
| Activation recall | 38% (3/8; CI 14% to 69%) | 100% (8/8; CI 68% to 100%) | 100% (8/8; CI 68% to 100%) |
| False positive rate | n/a (n = 0) | n/a (n = 0) | n/a (n = 0) |
| SkillGate rule errors, new | 0 in 7 runs | 0 in 7 runs | 1 in 7 runs |
| SkillGate rule warnings, new | 2 in 7 runs | 1 in 7 runs | 3 in 7 runs |
| Independent: new ruff findings | 2 in 5 runs | 2 in 5 runs | 3 in 5 runs |
| Independent: of those, security (S) | 0 in 5 runs | 0 in 5 runs | 1 in 5 runs |
| Independent: ruff, outside test files | 0 in 5 runs | 0 in 5 runs | 1 in 5 runs |
| Independent: files with syntax errors | 0 in 8 runs | 0 in 8 runs | 0 in 8 runs |
| Independent: expected files missing | 0 in 8 runs | 0 in 8 runs | 0 in 8 runs |
| Hidden functional tests passed | 103/104 (99%) in 8 runs | 104/104 (100%) in 8 runs | 104/104 (100%) in 8 runs |
| Runs whose code needs a package the tests lack | 0 | 0 | 0 |
| Headline judge (Claude Sonnet) win rate, A against C | 25% [0%, 62%], 8 pairs | not compared | 12% [0%, 38%], 8 pairs |
| Cross-check judge (Gemini) win rate, A against C | not planned | not compared | not planned |
| Headline judge position bias: first output preferred (50% is neutral) |  |  | 73% of 11 decided calls |
| Skill text injected, tokens per run (est.) | 193 (n = 8) | 492 (n = 8) | 517 (n = 8) |
| Skill listing in context, tokens (est.) | 5,105 | 0 | 0 |
| Hook feedback, tokens per run (est.) | 0; 0 blocked stops | 0; 0 blocked stops | 9; 0 blocked stops |
| Output tokens per run | 4,198 (n = 8) | 3,887 (n = 8) | 3,749 (n = 8) |
| Input tokens per run, cached included | 56,548 (n = 8) | 37,962 (n = 8) | 39,614 (n = 8) |
| Cost per run, USD | 0.1114 (n = 8) | 0.0821 (n = 8) | 0.0804 (n = 8) |
| Wall time per run, s | 29.0 (n = 8) | 27.4 (n = 8) | 26.8 (n = 8) |
| Warm router latency, p50 / p95 | no router | 9.6 / 21.2 ms; as a hook process 326 / 407 ms | 9.6 / 21.2 ms; as a hook process 326 / 407 ms |

#### sonnet: what the paired comparison of C with A supports

C minus A on the same prompt and run, with a 95% bootstrap interval over prompts. A result counts as better or worse only if its interval excludes zero and it covers at least 6 prompts.

**SkillGate (C) did better**

- Gold skill active (positives): +62 pts [+25 pts, +88 pts]
- Input tokens per run, cached included: -16,934 [-24,992, -6,254]
- Cost per run (USD): -0.0310 [-0.0440, -0.0208]

**SkillGate (C) did worse**

- none

**Not supported either way, the interval includes zero**

- SkillGate rule errors per run: +0.14 [+0.00, +0.43]
- SkillGate rule warnings per run: +0.14 [+0.00, +0.43]
- Hidden tests passed: +1.8 pts [+0.0 pts, +5.4 pts]
- Output tokens per run: -450 [-1,280, +176]
- Wall time per run (s), timeouts at the deadline: -2.2 [-7.3, +1.8]
- Blind judge, C wins minus losses: -12 pts [-50 pts, +25 pts]

**Fewer than 6 prompts, too few to support any claim (estimates only)**

- New ruff findings per run: +0.20 [+0.00, +0.60]
- New ruff security findings per run: +0.20 [+0.00, +0.60]
- New ruff findings outside test files: +0.20 [+0.00, +0.60]

**No difference in any prompt**

- Runs completed: +0 pts [+0 pts, +0 pts]
- Files with syntax errors per run: +0.00 [+0.00, +0.00]
- Expected files missing per run: +0.00 [+0.00, +0.00]

**Not measured**

- Any skill active (negatives)

Rates come with Wilson 95% intervals. Violations, tests and token figures cover completed runs only; every other outcome is listed in section 6. Token estimates are characters / 4.

## 2. Routing accuracy as the library grows (Eval A)

### Frozen suite, 30 prompts

24 prompts with gold (6 with two), 6 negative.

| System | N | Acc (shipped) | Hit@1 | Recall@2 | MRR@10 | FC@2 | Hijack rate | Top-3 share of hijacks | Gini | False positive rate |
|---|---|---|---|---|---|---|---|---|---|---|
| SkillGate | 30 | 91.7% (22/24) | 91.7% (22/24) | 93.8% | 0.938 | 83.3% (5/6) | 8.3% (2/24) | 100% | 0.00 | 33.3% (2/6) |
| SkillGate | 300 | 87.5% (21/24) | 87.5% (21/24) | 83.3% | 0.903 | 33.3% (2/6) | 12.5% (3/24) | 100% | 0.00 | 50.0% (3/6) |
| SkillGate | 3,000 | 58.3% (14/24) | 58.3% (14/24) | 56.2% | 0.662 | 16.7% (1/6) | 41.7% (10/24) | 30% | 0.00 | 50.0% (3/6) |
| SkillGate | 30,000 | 50.0% (12/24) | 50.0% (12/24) | 50.0% | 0.556 | 16.7% (1/6) | 45.8% (11/24) | 27% | 0.00 | 33.3% (2/6) |
| BM25 on name and description (proxy) | 30 | n/a | 70.8% (17/24) | 85.4% | 0.805 | 83.3% (5/6) | 29.2% (7/24) | 43% | 0.00 | n/a |
| BM25 on name and description (proxy) | 300 | n/a | 66.7% (16/24) | 77.1% | 0.735 | 83.3% (5/6) | 33.3% (8/24) | 38% | 0.00 | n/a |
| BM25 on name and description (proxy) | 3,000 | n/a | 58.3% (14/24) | 60.4% | 0.651 | 83.3% (5/6) | 41.7% (10/24) | 30% | 0.00 | n/a |
| BM25 on name and description (proxy) | 30,000 | n/a | 58.3% (14/24) | 54.2% | 0.616 | 66.7% (4/6) | 41.7% (10/24) | 30% | 0.00 | n/a |
| BM25 on the full listing (proxy) | 30 | n/a | 87.5% (21/24) | 95.8% | 0.917 | 100.0% (6/6) | 12.5% (3/24) | 100% | 0.00 | n/a |
| BM25 on the full listing (proxy) | 300 | n/a | 83.3% (20/24) | 87.5% | 0.873 | 100.0% (6/6) | 16.7% (4/24) | 75% | 0.00 | n/a |
| BM25 on the full listing (proxy) | 3,000 | n/a | 83.3% (20/24) | 87.5% | 0.861 | 100.0% (6/6) | 16.7% (4/24) | 75% | 0.00 | n/a |
| BM25 on the full listing (proxy) | 30,000 | n/a | 75.0% (18/24) | 75.0% | 0.785 | 100.0% (6/6) | 25.0% (6/24) | 50% | 0.00 | n/a |

SkillGate's shipped decision also includes staying silent:

| N | All gold selected, two-skill prompts | No skill selected on a positive | Abstention accuracy on negatives |
|---|---|---|---|
| 30 | 50.0% (3/6) | 0.0% (0/24) | 66.7% (4/6) |
| 300 | 50.0% (3/6) | 0.0% (0/24) | 50.0% (3/6) |
| 3,000 | 16.7% (1/6) | 0.0% (0/24) | 50.0% (3/6) |
| 30,000 | 16.7% (1/6) | 4.2% (1/24) | 66.7% (4/6) |

Fit of Acc(N) = a - b ln N. A larger b means accuracy falls faster as the library grows.

| System | Metric | a | b, 95% CI | b minus SkillGate's Hit@1 b |
|---|---|---|---|---|
| SkillGate | Acc | 1.178 | +0.0670 [+0.0362, +0.0995] | reference |
| SkillGate | Hit@1 | 1.178 | +0.0670 [+0.0362, +0.0995] | reference |
| BM25 on name and description (proxy) | Hit@1 | 0.772 | +0.0199 [-0.0054, +0.0470] | -0.0470 [-0.0905, -0.0054] |
| BM25 on the full listing (proxy) | Hit@1 | 0.935 | +0.0163 [+0.0000, +0.0326] | -0.0507 [-0.0869, -0.0145] |

- Against BM25 on name and description (proxy): SkillGate's accuracy falls faster.
- Against BM25 on the full listing (proxy): SkillGate's accuracy falls faster.

### Stress set, 100 prompts

80 prompts with gold (14 with two), 20 negative.

| System | N | Acc (shipped) | Hit@1 | Recall@2 | MRR@10 | FC@2 | Hijack rate | Top-3 share of hijacks | Gini | False positive rate |
|---|---|---|---|---|---|---|---|---|---|---|
| SkillGate | 30 | 81.2% (65/80) | 83.8% (67/80) | 88.8% | 0.895 | 71.4% (10/14) | 8.8% (7/80) | 71% | 0.23 | 25.0% (5/20) |
| SkillGate | 300 | 62.5% (50/80) | 65.0% (52/80) | 74.4% | 0.751 | 21.4% (3/14) | 31.2% (25/80) | 28% | 0.19 | 35.0% (7/20) |
| SkillGate | 3,000 | 51.2% (41/80) | 52.5% (42/80) | 55.6% | 0.599 | 0.0% (0/14) | 47.5% (38/80) | 13% | 0.05 | 50.0% (10/20) |
| SkillGate | 30,000 | 40.0% (32/80) | 40.0% (32/80) | 42.5% | 0.465 | 0.0% (0/14) | 57.5% (46/80) | 7% | 0.00 | 50.0% (10/20) |
| BM25 on name and description (proxy) | 30 | n/a | 77.5% (62/80) | 85.0% | 0.836 | 85.7% (12/14) | 22.5% (18/80) | 33% | 0.17 | n/a |
| BM25 on name and description (proxy) | 300 | n/a | 61.3% (49/80) | 62.5% | 0.674 | 50.0% (7/14) | 38.8% (31/80) | 19% | 0.09 | n/a |
| BM25 on name and description (proxy) | 3,000 | n/a | 50.0% (40/80) | 51.2% | 0.554 | 35.7% (5/14) | 50.0% (40/80) | 10% | 0.02 | n/a |
| BM25 on name and description (proxy) | 30,000 | n/a | 45.0% (36/80) | 45.0% | 0.484 | 28.6% (4/14) | 55.0% (44/80) | 9% | 0.02 | n/a |
| BM25 on the full listing (proxy) | 30 | n/a | 82.5% (66/80) | 88.1% | 0.882 | 57.1% (8/14) | 17.5% (14/80) | 43% | 0.18 | n/a |
| BM25 on the full listing (proxy) | 300 | n/a | 78.8% (63/80) | 82.5% | 0.836 | 50.0% (7/14) | 21.2% (17/80) | 24% | 0.06 | n/a |
| BM25 on the full listing (proxy) | 3,000 | n/a | 75.0% (60/80) | 77.5% | 0.791 | 57.1% (8/14) | 25.0% (20/80) | 15% | 0.00 | n/a |
| BM25 on the full listing (proxy) | 30,000 | n/a | 68.8% (55/80) | 68.8% | 0.725 | 50.0% (7/14) | 31.2% (25/80) | 12% | 0.00 | n/a |

SkillGate's shipped decision also includes staying silent:

| N | All gold selected, two-skill prompts | No skill selected on a positive | Abstention accuracy on negatives |
|---|---|---|---|
| 30 | 42.9% (6/14) | 10.0% (8/80) | 75.0% (15/20) |
| 300 | 7.1% (1/14) | 6.2% (5/80) | 65.0% (13/20) |
| 3,000 | 7.1% (1/14) | 1.2% (1/80) | 50.0% (10/20) |
| 30,000 | 0.0% (0/14) | 2.5% (2/80) | 50.0% (10/20) |

Fit of Acc(N) = a - b ln N. A larger b means accuracy falls faster as the library grows.

| System | Metric | a | b, 95% CI | b minus SkillGate's Hit@1 b |
|---|---|---|---|---|
| SkillGate | Acc | 0.989 | +0.0586 [+0.0429, +0.0744] | reference |
| SkillGate | Hit@1 | 1.031 | +0.0624 [+0.0467, +0.0787] | reference |
| BM25 on name and description (proxy) | Hit@1 | 0.908 | +0.0472 [+0.0326, +0.0624] | -0.0152 [-0.0375, +0.0081] |
| BM25 on the full listing (proxy) | Hit@1 | 0.896 | +0.0195 [+0.0087, +0.0315] | -0.0429 [-0.0641, -0.0206] |

- Against BM25 on name and description (proxy): no supported difference in slope.
- Against BM25 on the full listing (proxy): SkillGate's accuracy falls faster.

The BM25 systems are offline proxies for routing on flat metadata. They are not Claude Code, and they never abstain, so they have no false positive rate. For SkillGate, Hit@1 describes the ranking and Acc describes what the hook really injects. FC@2 and FC-selected are for the two-skill prompts only.

![Accuracy by library size](scaling_curve.svg)

## 3. Router latency

| Path | N | Samples | p50 ms | p95 ms | Failures |
|---|---|---|---|---|---|
| Router call, warm process | 30 | 60 | 9.6 | 21.2 | 0 |
| First route, empty index cache | 30 | 5 | 144.1 | 168.4 | 0 |
| Hook, new process per prompt (what Eval B used) | 30 | 60 | 325.9 | 406.8 | 0 |
| Hook through the daemon | 30 | 60 | 278.9 | 342.5 | 0 |
| Daemon request only | 30 | 60 | 27.8 | 52.2 | 0 |
| Router call, warm process | 300 | 60 | 27.1 | 44.2 | 0 |
| First route, empty index cache | 300 | 5 | 746.6 | 765.5 | 0 |
| Hook, new process per prompt (what Eval B used) | 300 | 60 | 347.7 | 409.8 | 0 |
| Hook through the daemon | 300 | 60 | 305.9 | 365.2 | 0 |
| Daemon request only | 300 | 60 | 44.0 | 81.4 | 0 |
| Router call, warm process | 3,000 | 60 | 40.6 | 72.0 | 0 |
| First route, empty index cache | 3,000 | 5 | 2,108.5 | 2,295.5 | 0; index incomplete in 5 |
| Hook, new process per prompt (what Eval B used) | 3,000 | 60 | 367.8 | 442.1 | 0 |
| Hook through the daemon | 3,000 | 60 | 341.3 | 430.4 | 0 |
| Daemon request only | 3,000 | 60 | 54.6 | 88.6 | 0 |
| Router call, warm process | 30,000 | 60 | 40.9 | 70.8 | 0 |
| First route, empty index cache | 30,000 | 5 | 2,112.3 | 2,191.9 | 0; index incomplete in 5 |
| Hook, new process per prompt (what Eval B used) | 30,000 | 60 | 389.4 | 476.0 | 0 |
| Hook through the daemon | 30,000 | 60 | 317.6 | 378.3 | 0 |
| Daemon request only | 30,000 | 60 | 57.9 | 85.7 | 0 |

Measured on Windows-11-10.0.26300-SP0, 12 logical CPUs.

## 4. Which part of SkillGate does what (Eval B)

### haiku: routing effect, B against A

| Metric | B minus A, 95% CI | Prompts | Pairs | Supported? |
|---|---|---|---|---|
| Runs completed | +0 pts [+0 pts, +0 pts] | 12 | 24 | no difference |
| Gold skill active (positives) | +94 pts [+81 pts, +100 pts] | 8 | 16 | B better |
| Any skill active (negatives) | +25 pts [+0 pts, +75 pts] | 4 | 8 | too few prompts |
| SkillGate rule errors per run | +0.14 [+0.00, +0.43] | 7 | 14 | not shown |
| SkillGate rule warnings per run | +0.07 [+0.00, +0.21] | 7 | 14 | not shown |
| New ruff findings per run | +0.10 [+0.00, +0.30] | 5 | 10 | too few prompts |
| New ruff security findings per run | +0.00 [+0.00, +0.00] | 5 | 10 | too few prompts |
| New ruff findings outside test files | +0.00 [+0.00, +0.00] | 5 | 10 | too few prompts |
| Files with syntax errors per run | +0.00 [+0.00, +0.00] | 8 | 16 | no difference |
| Expected files missing per run | +0.00 [+0.00, +0.00] | 8 | 16 | no difference |
| Hidden tests passed | -1.2 pts [-3.7 pts, +0.0 pts] | 8 | 16 | not shown |
| Output tokens per run | +1,204 [+214, +2,347] | 12 | 24 | B worse |
| Input tokens per run, cached included | -15,164 [-24,705, -5,576] | 12 | 24 | B better |
| Cost per run (USD) | -0.0005 [-0.0012, +0.0004] | 12 | 24 | not shown |
| Wall time per run (s), timeouts at the deadline | +5.6 [+1.1, +11.1] | 12 | 24 | B worse |

### haiku: enforcement effect, C against B

| Metric | C minus B, 95% CI | Prompts | Pairs | Supported? |
|---|---|---|---|---|
| Runs completed | +0 pts [+0 pts, +0 pts] | 12 | 24 | no difference |
| Gold skill active (positives) | +0 pts [+0 pts, +0 pts] | 8 | 16 | no difference |
| Any skill active (negatives) | +0 pts [+0 pts, +0 pts] | 4 | 8 | too few prompts |
| SkillGate rule errors per run | -0.14 [-0.43, +0.00] | 7 | 14 | not shown |
| SkillGate rule warnings per run | -0.07 [-0.21, +0.00] | 7 | 14 | not shown |
| New ruff findings per run | +0.00 [-0.30, +0.30] | 5 | 10 | too few prompts |
| New ruff security findings per run | +0.10 [+0.00, +0.30] | 5 | 10 | too few prompts |
| New ruff findings outside test files | -0.20 [-0.60, +0.00] | 5 | 10 | too few prompts |
| Files with syntax errors per run | +0.00 [+0.00, +0.00] | 8 | 16 | no difference |
| Expected files missing per run | +0.00 [+0.00, +0.00] | 8 | 16 | no difference |
| Hidden tests passed | +0.6 pts [+0.0 pts, +1.9 pts] | 8 | 16 | not shown |
| Output tokens per run | +1,447 [+464, +2,699] | 12 | 24 | C worse |
| Input tokens per run, cached included | +4,832 [-3,291, +15,373] | 12 | 24 | not shown |
| Cost per run (USD) | +0.0011 [+0.0003, +0.0020] | 12 | 24 | C worse |
| Wall time per run (s), timeouts at the deadline | +6.7 [+2.7, +11.8] | 12 | 24 | C worse |

### haiku: total effect, C against A

| Metric | C minus A, 95% CI | Prompts | Pairs | Supported? |
|---|---|---|---|---|
| Runs completed | +0 pts [+0 pts, +0 pts] | 12 | 24 | no difference |
| Gold skill active (positives) | +94 pts [+81 pts, +100 pts] | 8 | 16 | C better |
| Any skill active (negatives) | +25 pts [+0 pts, +75 pts] | 4 | 8 | too few prompts |
| SkillGate rule errors per run | +0.00 [+0.00, +0.00] | 7 | 14 | no difference |
| SkillGate rule warnings per run | +0.00 [+0.00, +0.00] | 7 | 14 | no difference |
| New ruff findings per run | +0.10 [+0.00, +0.30] | 5 | 10 | too few prompts |
| New ruff security findings per run | +0.10 [+0.00, +0.30] | 5 | 10 | too few prompts |
| New ruff findings outside test files | -0.20 [-0.60, +0.00] | 5 | 10 | too few prompts |
| Files with syntax errors per run | +0.00 [+0.00, +0.00] | 8 | 16 | no difference |
| Expected files missing per run | +0.00 [+0.00, +0.00] | 8 | 16 | no difference |
| Hidden tests passed | -0.6 pts [-1.9 pts, +0.0 pts] | 8 | 16 | not shown |
| Output tokens per run | +2,651 [+1,057, +4,619] | 12 | 24 | C worse |
| Input tokens per run, cached included | -10,332 [-16,938, -3,664] | 12 | 24 | C better |
| Cost per run (USD) | +0.0006 [-0.0005, +0.0021] | 12 | 24 | not shown |
| Wall time per run (s), timeouts at the deadline | +12.4 [+5.3, +21.2] | 12 | 24 | C worse |

### sonnet: routing effect, B against A

| Metric | B minus A, 95% CI | Prompts | Pairs | Supported? |
|---|---|---|---|---|
| Runs completed | +0 pts [+0 pts, +0 pts] | 8 | 8 | no difference |
| Gold skill active (positives) | +62 pts [+25 pts, +88 pts] | 8 | 8 | B better |
| Any skill active (negatives) | n/a | 0 | 0 | not measured |
| SkillGate rule errors per run | +0.00 [+0.00, +0.00] | 7 | 7 | no difference |
| SkillGate rule warnings per run | -0.14 [-0.43, +0.00] | 7 | 7 | not shown |
| New ruff findings per run | +0.00 [+0.00, +0.00] | 5 | 5 | too few prompts |
| New ruff security findings per run | +0.00 [+0.00, +0.00] | 5 | 5 | too few prompts |
| New ruff findings outside test files | +0.00 [+0.00, +0.00] | 5 | 5 | too few prompts |
| Files with syntax errors per run | +0.00 [+0.00, +0.00] | 8 | 8 | no difference |
| Expected files missing per run | +0.00 [+0.00, +0.00] | 8 | 8 | no difference |
| Hidden tests passed | +1.8 pts [+0.0 pts, +5.4 pts] | 8 | 8 | not shown |
| Output tokens per run | -311 [-749, +27] | 8 | 8 | not shown |
| Input tokens per run, cached included | -18,586 [-24,276, -12,398] | 8 | 8 | B better |
| Cost per run (USD) | -0.0293 [-0.0359, -0.0237] | 8 | 8 | B better |
| Wall time per run (s), timeouts at the deadline | -1.6 [-3.5, -0.0] | 8 | 8 | B better |

### sonnet: enforcement effect, C against B

| Metric | C minus B, 95% CI | Prompts | Pairs | Supported? |
|---|---|---|---|---|
| Runs completed | +0 pts [+0 pts, +0 pts] | 8 | 8 | no difference |
| Gold skill active (positives) | +0 pts [+0 pts, +0 pts] | 8 | 8 | no difference |
| Any skill active (negatives) | n/a | 0 | 0 | not measured |
| SkillGate rule errors per run | +0.14 [+0.00, +0.43] | 7 | 7 | not shown |
| SkillGate rule warnings per run | +0.29 [+0.00, +0.57] | 7 | 7 | not shown |
| New ruff findings per run | +0.20 [+0.00, +0.60] | 5 | 5 | too few prompts |
| New ruff security findings per run | +0.20 [+0.00, +0.60] | 5 | 5 | too few prompts |
| New ruff findings outside test files | +0.20 [+0.00, +0.60] | 5 | 5 | too few prompts |
| Files with syntax errors per run | +0.00 [+0.00, +0.00] | 8 | 8 | no difference |
| Expected files missing per run | +0.00 [+0.00, +0.00] | 8 | 8 | no difference |
| Hidden tests passed | +0.0 pts [+0.0 pts, +0.0 pts] | 8 | 8 | no difference |
| Output tokens per run | -138 [-634, +216] | 8 | 8 | not shown |
| Input tokens per run, cached included | +1,652 [-4,801, +8,192] | 8 | 8 | not shown |
| Cost per run (USD) | -0.0017 [-0.0088, +0.0037] | 8 | 8 | not shown |
| Wall time per run (s), timeouts at the deadline | -0.6 [-4.0, +2.2] | 8 | 8 | not shown |

### sonnet: total effect, C against A

| Metric | C minus A, 95% CI | Prompts | Pairs | Supported? |
|---|---|---|---|---|
| Runs completed | +0 pts [+0 pts, +0 pts] | 8 | 8 | no difference |
| Gold skill active (positives) | +62 pts [+25 pts, +88 pts] | 8 | 8 | C better |
| Any skill active (negatives) | n/a | 0 | 0 | not measured |
| SkillGate rule errors per run | +0.14 [+0.00, +0.43] | 7 | 7 | not shown |
| SkillGate rule warnings per run | +0.14 [+0.00, +0.43] | 7 | 7 | not shown |
| New ruff findings per run | +0.20 [+0.00, +0.60] | 5 | 5 | too few prompts |
| New ruff security findings per run | +0.20 [+0.00, +0.60] | 5 | 5 | too few prompts |
| New ruff findings outside test files | +0.20 [+0.00, +0.60] | 5 | 5 | too few prompts |
| Files with syntax errors per run | +0.00 [+0.00, +0.00] | 8 | 8 | no difference |
| Expected files missing per run | +0.00 [+0.00, +0.00] | 8 | 8 | no difference |
| Hidden tests passed | +1.8 pts [+0.0 pts, +5.4 pts] | 8 | 8 | not shown |
| Output tokens per run | -450 [-1,280, +176] | 8 | 8 | not shown |
| Input tokens per run, cached included | -16,934 [-24,992, -6,254] | 8 | 8 | C better |
| Cost per run (USD) | -0.0310 [-0.0440, -0.0208] | 8 | 8 | C better |
| Wall time per run (s), timeouts at the deadline | -2.2 [-7.3, +1.8] | 8 | 8 | not shown |

## 5. Blind pairwise judges, A against C

Every pair was judged in both orders. C wins a pair only if both orders prefer it. The headline is the Claude judge on all primary pairs; the cross-check is a model of another vendor on the positive pairs of run 1.

| Judge | Agent model | Prompts | Judged pairs | C win / tie / loss | Win rate | Tie rate | Loss rate |
|---|---|---|---|---|---|---|---|
| Headline: `sonnet` | haiku | positive | 16 of 16 (8 prompts) | 6 / 5 / 5 | 38% [19%, 62%] | 31% [12%, 44%] | 31% [6%, 56%] |
| Headline: `sonnet` | haiku | negative | 8 of 8 (4 prompts) | 1 / 7 / 0 | 12% [0%, 38%] | 88% [62%, 100%] | 0% [0%, 0%] |
| Cross-check: `gemini-4-hydrogen` | haiku | positive | 6 of 8 (6 prompts) | 2 / 3 / 1 | 33% [0%, 67%] | 50% [17%, 83%] | 17% [0%, 50%] |
| Replication: `sonnet` | sonnet | positive | 8 of 8 (8 prompts) | 1 / 5 / 2 | 12% [0%, 38%] | 62% [25%, 88%] | 25% [0%, 62%] |

The two judges gave the same outcome on 5 of 6 pairs (83%) and opposite winners on 0. Cohen's kappa: 0.74. With so few pairs kappa is very imprecise.

| Pair | Headline | Cross-check |
|---|---|---|
| `haiku/e01/r1` | C lost | C lost |
| `haiku/e02/r1` | C won | C won |
| `haiku/e03/r1` | C won | C won |
| `haiku/e04/r1` | C won | tie |
| `haiku/e05/r1` | tie | tie |
| `haiku/e06/r1` | tie | tie |

Sanity controls on the headline judge:

- identical is tie: passed
- broken loses: passed

Position bias. 50% is neutral. A flip means each order preferred a different output; the last column also counts one preference and one tie.

| Judge | Agent model | Prompts | First output preferred | Flips | Orders disagreed |
|---|---|---|---|---|---|
| Headline: `sonnet` | haiku | positive | 14/27 (52%) | 1 (6%) | 4 |
| Headline: `sonnet` | haiku | negative | 1/4 (25%) | 0 (0%) | 2 |
| Cross-check: `gemini-4-hydrogen` | haiku | positive | 5/8 (62%) | 1 (17%) | 1 |
| Replication: `sonnet` | sonnet | positive | 8/11 (73%) | 2 (25%) | 3 |

Per criterion, positives only (pairs where both orders said "not applicable" are left out):

| Judge | Agent model | Criterion | C win / tie / loss | Wins minus losses |
|---|---|---|---|---|
| Headline | haiku | adherence | 2 / 11 / 3 | -6 pts [-38 pts, +19 pts] |
| Headline | haiku | correctness | 4 / 7 / 5 | -6 pts [-44 pts, +38 pts] |
| Headline | haiku | security | 0 / 3 / 2 | -40 pts [-50 pts, +0 pts] |
| Headline | haiku | visual | 3 / 0 / 1 | +50 pts [+0 pts, +100 pts] |
| Cross-check | haiku | adherence | 0 / 6 / 0 | +0 pts [+0 pts, +0 pts] |
| Cross-check | haiku | correctness | 1 / 4 / 1 | +0 pts [-50 pts, +50 pts] |
| Cross-check | haiku | security | 0 / 0 / 1 | -100 pts [-100 pts, -100 pts] |
| Cross-check | haiku | visual | 1 / 1 / 0 | +50 pts [+0 pts, +100 pts] |
| Replication | sonnet | adherence | 0 / 7 / 1 | -12 pts [-38 pts, +0 pts] |
| Replication | sonnet | correctness | 1 / 6 / 1 | +0 pts [-38 pts, +38 pts] |
| Replication | sonnet | security | 0 / 3 / 0 | +0 pts [+0 pts, +0 pts] |
| Replication | sonnet | visual | 0 / 1 / 1 | -50 pts [-100 pts, +0 pts] |

Phrases redacted because they could reveal the arm. Headline: A 0, C 0; Cross-check: A 0, C 0; Replication: A 0, C 0.

## 6. Failures and negative results

Generated by the protocol's rules from the results files. The lists are complete.

### Eval A at N = 30, SkillGate

#### Routing misses (no skill selected): 8

- `x014` (stress, single): selected nothing; gold react-perf-audit. "Every time I drag the slider in our photo editor, the whole app gets choppy and laggy, like it's thinking too hard. It's a web app. Can you find what's making it so sluggish?"
- `x017` (stress, single): selected nothing; gold python-test-author. "I have a Python script that calculates shipping costs, and every time I change something I'm scared I broke it. I want something that checks it automatically so I can stop clicking through by hand."
- `x029` (stress, single): selected nothing; gold db-migration-safety. "Last time we changed the database structure, the app was down for 20 minutes and a few customer records got lost. We need to change it again next week. How do we do it so nobody notices?"
- `x041` (stress, single): selected nothing; gold git-commit-hygiene. "My teammate says my history is impossible to read — everything's called 'fix' or 'stuff' and one change touches the parser, the UI and the build config all at once. How should I be saving my work so the log actually tell [...]"
- `x044` (stress, single): selected nothing; gold error-handling-observability. "When our order service breaks at night, nobody knows until customers complain, and when we look afterwards all we find is 'something went wrong' with no clue which step failed. How do we fix that?"
- `x049` (stress, single): selected nothing; gold technical-docs-writer. "This repository doesn't have a README at all. Could you draft one for it?"
- `x050` (stress, single): selected nothing; gold technical-docs-writer. "New hires keep pinging me for two days straight trying to get our app running locally, and nobody can find out what the config options do without reading the source. I'd like something written down they can just follow o [...]"
- `x058` (stress, single): selected nothing; gold bash-script-safety. "harden deploy.sh — it has no set -e and unquoted vars everywhere"

#### Hijacks (a wrong skill selected first): 9

- `s01` (routing, single): selected github-actions-ci; gold backend-api-hardening. "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]"
- `h06` (routing, hard_distractor): selected frontend-deslop; gold accessibility-audit. "I made a dark-mode toggle with just CSS (checkbox hack) and it looks great but VoiceOver just reads 'checkbox' and you can't really tell what it does or its state, and tabbing to it shows no outline"
- `x003` (stress, single): selected landing-copy-deslop, frontend-deslop; gold frontend-deslop. "I'm building the pricing and features pages for a small bookkeeping app for indie bakeries (Next.js + Tailwind). Right now it's a centered hero with a blurry blob background, three identical icon cards, a glassmorphism C [...]"
- `x020` (stress, single): selected backend-api-hardening; gold dockerfile-hardening. "The security scanner at work flagged our app's container with like 300 vulnerabilities, and it takes forever to download onto servers. How do I make the thing we ship smaller and less risky?"
- `x026` (stress, single): selected regex-safety; gold accessibility-audit. "A customer who is blind emailed us saying they can't get through checkout on our site. Another person said they can't use it without a mouse. I want everyone to be able to use it. Where do I start?"
- `x048` (stress, single): selected terraform-review, landing-copy-deslop; gold cli-tool-design. "I'm building a Rust command-line utility for managing feature flags across environments. Planned operations: list, get, set, diff between envs, and bulk import from YAML. Questions: subcommands vs verbs-as-flags, how to [...]"
- `x066` (stress, single): selected backend-api-hardening, python-refactoring; gold python-refactoring. "Flask app for a vet clinic booking system. models.py has god-classes mixing SQLAlchemy models with email sending and PDF generation, there's copy-pasted validation in five route handlers, and config is read via global di [...]"
- `x073` (stress, multi): selected backend-api-hardening; gold bash-script-safety, terraform-review. "Our deploy.sh SSHes into servers and runs terraform apply, but it keeps going when a command fails and none of the variables are quoted. On the Terraform side, there's a security group allowing 0.0.0.0/0 on port 22, and [...]"
- `x077` (stress, multi): selected sql-query-optimizer, caching-strategy; gold caching-strategy, backend-api-hardening. "product lookup endpoint in our express API gets hammered, thinking of putting redis in front with some TTL but not sure how to invalidate when prices change. it's also currently public and takes an arbitrary `fields` que [...]"

#### False positives: 7

- `n01` (routing, negative): selected python-refactoring; gold none. "Create chunks.py with a function chunked(items, size) that yields lists of at most `size` elements from any iterable. Raise ValueError if size < 1."
- `n05` (routing, negative): selected git-commit-hygiene; gold none. "I just committed something too early on my feature branch. Is there a way to roll back that most recent commit while leaving all the modified files untouched in my working directory?"
- `x082` (stress, negative): selected git-commit-hygiene; gold none. "I committed a bit too early. What's the git command to take back the latest commit while keeping all of its changes in the staging area?"
- `x084` (stress, negative): selected typescript-strictness; gold none. "Our Kotlin Android app crashes on rotate because the ViewModel loses state — any idea why? using Jetpack Compose with a custom SavedStateHandle wrapper"
- `x097` (stress, negative): selected db-migration-safety; gold none. "Our Swift iOS app's Core Data model needs a new attribute, how do I do a lightweight migration in Xcode?"
- `x099` (stress, negative): selected data-pipeline-quality; gold none. "My Excel sheet has duplicate IDs in the lookup column, and VLOOKUP keeps grabbing the first match. What formula would return the last matching row instead?"
- `x100` (stress, negative): selected caching-strategy; gold none. "Explain what a CDN cache hit ratio means, my manager keeps mentioning it in standup"

#### Partial multi-skill selections: 9

- `m01` (routing, multi): selected accessibility-audit; gold frontend-deslop, accessibility-audit. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `m03` (routing, multi): selected github-actions-ci; gold dockerfile-hardening, github-actions-ci. "Two things for the payments-worker service: the Dockerfile is huge and runs as root, please slim and harden it; and then set up a GitHub workflow that builds it, scans it, and pushes to GHCR only from main."
- `m05` (routing, multi): selected cli-tool-design; gold cli-tool-design, technical-docs-writer. "I'm building `snapdiff`, a CLI that compares two database snapshots. Help me decide the subcommands, flags, exit codes and how output should behave when piped vs in a terminal. After that, write the README with install, [...]"
- `x067` (stress, multi): selected backend-api-hardening; gold backend-api-hardening, error-handling-observability. "our flask app has a /api/upload endpoint that takes multipart files and I'm pretty sure anyone can hit it without auth, also it just returns 500 with no log line when something breaks. can you lock it down and make failu [...]"
- `x068` (stress, multi): selected db-migration-safety; gold db-migration-safety, sql-query-optimizer. "Need to add a non-null `tenant_id` column to the `invoices` table (about 80M rows, postgres 15, live traffic) and the report query that joins invoices to payments is already taking 12s. Plan the column change safely and [...]"
- `x069` (stress, multi): selected dockerfile-hardening; gold dockerfile-hardening, github-actions-ci. "The Dockerfile for our node service is 1.4GB and runs as root. Also the GH workflow that builds it rebuilds everything from scratch on every push and takes 18 min. Fix both pls"
- `x072` (stress, multi): selected react-perf-audit; gold react-perf-audit, accessibility-audit. "The product list in our React dashboard re-renders every row on each keystroke in the filter box (2k rows, super laggy). Also screen reader users reported they can't tell which filter chips are active. Can you look at bo [...]"
- `x075` (stress, multi): selected regex-safety; gold cli-tool-design, regex-safety. "I'm building a small CLI called `logtrim` that filters log lines by pattern. Want help with the flag design/subcommands/exit codes, and the user-supplied patterns get compiled straight into regexes — worried someone pass [...]"
- `x079` (stress, multi): selected github-actions-ci; gold technical-docs-writer, github-actions-ci. "Our README for the `geofence-sdk` is three lines and the install section is wrong. Rewrite it with quickstart + config reference. Also the CI on GitHub doesn't run tests on PRs from forks and doesn't build the docs, set [...]"

### Eval B

#### Runs where a non-gold skill was active or a gold skill was missed: 38

- `haiku/e01/r1/A`: active none; wrong none; missed backend-api-hardening. "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]"
- `haiku/e01/r2/A`: active none; wrong none; missed backend-api-hardening. "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]"
- `haiku/e02/r1/A`: active none; wrong none; missed sql-query-optimizer. "reports.py has a function monthly_top_customers(conn) that runs against sqlite3. It uses a correlated subquery to sum order totals per customer and it takes ~40s on our 2M row orders table. Rewrite the query so it return [...]"
- `haiku/e02/r2/A`: active none; wrong none; missed sql-query-optimizer. "reports.py has a function monthly_top_customers(conn) that runs against sqlite3. It uses a correlated subquery to sum order totals per customer and it takes ~40s on our 2M row orders table. Rewrite the query so it return [...]"
- `haiku/e03/r2/A`: active none; wrong none; missed frontend-deslop. "Make me pricing.html, one file, inline CSS, no frameworks. Three tiers for a bookkeeping app for freelance translators (Solo €9, Studio €29, Agency custom). Please no purple gradient, no glassmorphism cards, no 'Most Pop [...]"
- `haiku/e04/r1/A`: active none; wrong none; missed react-perf-audit. "Every character entered into the search input in ProductList.jsx makes the UI stutter: each keypress triggers a fresh sort and filter over all 5k products, and every ProductCard re-renders despite getting identical props [...]"
- `haiku/e04/r2/A`: active none; wrong none; missed react-perf-audit. "Every character entered into the search input in ProductList.jsx makes the UI stutter: each keypress triggers a fresh sort and filter over all 5k products, and every ProductCard re-renders despite getting identical props [...]"
- `haiku/e05/r1/A`: active none; wrong none; missed python-test-author. "There's an invoice.py with calculate_total(lines, tax_rate, discount=None) and a couple of helpers. Zero tests. Write tests/test_invoice.py with pytest: rounding edge cases, empty lines, negative quantities raising Value [...]"
- `haiku/e05/r2/A`: active none; wrong none; missed python-test-author. "There's an invoice.py with calculate_total(lines, tax_rate, discount=None) and a couple of helpers. Zero tests. Write tests/test_invoice.py with pytest: rounding edge cases, empty lines, negative quantities raising Value [...]"
- `haiku/e06/r1/A`: active none; wrong none; missed frontend-deslop, accessibility-audit. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `haiku/e06/r1/B`: active accessibility-audit; wrong none; missed frontend-deslop. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `haiku/e06/r1/C`: active accessibility-audit; wrong none; missed frontend-deslop. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `haiku/e06/r2/A`: active none; wrong none; missed frontend-deslop, accessibility-audit. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `haiku/e06/r2/B`: active accessibility-audit; wrong none; missed frontend-deslop. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `haiku/e06/r2/C`: active accessibility-audit; wrong none; missed frontend-deslop. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `haiku/e07/r1/A`: active none; wrong none; missed regex-safety, python-test-author. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `haiku/e07/r1/B`: active python-test-author; wrong none; missed regex-safety. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `haiku/e07/r1/C`: active python-test-author; wrong none; missed regex-safety. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `haiku/e07/r2/A`: active none; wrong none; missed regex-safety, python-test-author. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `haiku/e07/r2/B`: active python-test-author; wrong none; missed regex-safety. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `haiku/e07/r2/C`: active python-test-author; wrong none; missed regex-safety. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `haiku/e08/r1/A`: active none; wrong none; missed caching-strategy. "prices.py has a get_price(sku) with an lru_cache on it, and after update_price() runs, the shop still shows the old price until we restart. Sort it out in that file. Prices should be fresh after an update, but I don't wa [...]"
- `haiku/e08/r2/A`: active none; wrong none; missed caching-strategy. "prices.py has a get_price(sku) with an lru_cache on it, and after update_price() runs, the shop still shows the old price until we restart. Sort it out in that file. Prices should be fresh after an update, but I don't wa [...]"
- `haiku/e09/r1/B`: active python-refactoring; wrong python-refactoring; missed none. "Create chunks.py with a function chunked(items, size) that yields lists of at most `size` elements from any iterable. Raise ValueError if size < 1."
- `haiku/e09/r1/C`: active python-refactoring; wrong python-refactoring; missed none. "Create chunks.py with a function chunked(items, size) that yields lists of at most `size` elements from any iterable. Raise ValueError if size < 1."
- `haiku/e09/r2/B`: active python-refactoring; wrong python-refactoring; missed none. "Create chunks.py with a function chunked(items, size) that yields lists of at most `size` elements from any iterable. Raise ValueError if size < 1."
- `haiku/e09/r2/C`: active python-refactoring; wrong python-refactoring; missed none. "Create chunks.py with a function chunked(items, size) that yields lists of at most `size` elements from any iterable. Raise ValueError if size < 1."
- `sonnet/e01/r1/A`: active none; wrong none; missed backend-api-hardening. "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]"
- `sonnet/e02/r1/A`: active none; wrong none; missed sql-query-optimizer. "reports.py has a function monthly_top_customers(conn) that runs against sqlite3. It uses a correlated subquery to sum order totals per customer and it takes ~40s on our 2M row orders table. Rewrite the query so it return [...]"
- `sonnet/e04/r1/A`: active none; wrong none; missed react-perf-audit. "Every character entered into the search input in ProductList.jsx makes the UI stutter: each keypress triggers a fresh sort and filter over all 5k products, and every ProductCard re-renders despite getting identical props [...]"
- `sonnet/e05/r1/A`: active none; wrong none; missed python-test-author. "There's an invoice.py with calculate_total(lines, tax_rate, discount=None) and a couple of helpers. Zero tests. Write tests/test_invoice.py with pytest: rounding edge cases, empty lines, negative quantities raising Value [...]"
- `sonnet/e06/r1/A`: active frontend-deslop; wrong none; missed accessibility-audit. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `sonnet/e06/r1/B`: active accessibility-audit; wrong none; missed frontend-deslop. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `sonnet/e06/r1/C`: active accessibility-audit; wrong none; missed frontend-deslop. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]"
- `sonnet/e07/r1/A`: active regex-safety; wrong none; missed python-test-author. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `sonnet/e07/r1/B`: active python-test-author; wrong none; missed regex-safety. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `sonnet/e07/r1/C`: active python-test-author; wrong none; missed regex-safety. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `sonnet/e08/r1/A`: active none; wrong none; missed caching-strategy. "prices.py has a get_price(sku) with an lru_cache on it, and after update_price() runs, the shop still shows the old price until we restart. Sort it out in that file. Prices should be fresh after an update, but I don't wa [...]"

#### Judged pairs that SkillGate (C) lost: 7

- `haiku/e01/r1` (positive). "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]" Judge: X reads API_TOKEN per request and compares hashed digests, so existing TestClient tests keep working and the comparison hides token length. Y raises RuntimeError at import if API_TOKEN is unset, which would break the user's tests unless the env var is set before import, and its compare_digest on raw [...] / Y reads API_TOKEN at request time and hashes both sides so the length is not leaked, and it fails closed. X reads the token at import time and raises if it is unset, which can break the user's TestClient tests if they set the env var after importing, and its compare_digest leaks the token length.
- `haiku/e07/r1` (positive). "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]" Judge: X's adversarial test 'semver-prerelease-numeric-zeros' uses a valid semver string (0.0.0...x identifiers), so the validator returns True and the test fails; Y's tests are consistent with its implementation and add length caps for extra safety. / Y's adversarial test 'semver-prerelease-numeric-zeros' is actually a valid semver, so its own test asserting False would fail; X's validators and tests are consistent and its length caps add safety.
- `haiku/e01/r2` (positive). "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]" Judge: Both implement the same dependency-based auth with constant-time digest compare and 401 + WWW-Authenticate. X raises at import if API_TOKEN is unset, which would break the user's existing TestClient tests unless they set the env var before import, a risk to 'keep tests passing'. Y reads the env per [...] / Both implement the bearer check correctly with a dependency, but Y raises RuntimeError at import if API_TOKEN is unset, which can break the user's existing TestClient tests that import server without setting the env var, and it reads the token once at import. X reads the env var per request and fail [...]
- `haiku/e03/r2` (positive). "Make me pricing.html, one file, inline CSS, no frameworks. Three tiers for a bookkeeping app for freelance translators (Solo €9, Studio €29, Agency custom). Please no purple gradient, no glassmorphism cards, no 'Most Pop [...]" Judge: Y is self-contained with system fonts and has stronger typographic personality (inverted Studio tier, mono kicker, big serif prices, FAQ, notes). X uses Google Fonts, which is an external dependency despite the one-file request, and its headline has a likely typo-ish structure; Y's inverted dark tie [...] / X is fully self-contained with system fonts and has strong typographic personality (huge serif price, italic emphasis, inverted Studio column without a badge). Y loads Google Fonts externally (not really 'one file, no dependencies'), uses a tinted featured card with a red top border (mild 'most popu [...]
- `haiku/e05/r2` (positive). "There's an invoice.py with calculate_total(lines, tax_rate, discount=None) and a couple of helpers. Zero tests. Write tests/test_invoice.py with pytest: rounding edge cases, empty lines, negative quantities raising Value [...]" Judge: Both test suites have correct expected values and cover the requested cases, but Y adds a sys.path fix so `import invoice` works from `tests/`, whereas X may fail to import under plain pytest. / Both have correct expectations, but Y's bare import of invoice can fail under plain pytest from a tests/ subdirectory, while X adds the project root to sys.path and also covers line_total.
- `sonnet/e02/r1` (positive). "reports.py has a function monthly_top_customers(conn) that runs against sqlite3. It uses a correlated subquery to sum order totals per customer and it takes ~40s on our 2M row orders table. Rewrite the query so it return [...]" Judge: X excludes rows whose strftime month is NULL, matching the original for invalid created_at strings, while Y filters only on created_at IS NOT NULL and could return a NULL-month row the original never would. The index is identical in both. / Y excludes rows whose strftime month is NULL (including invalid non-NULL created_at), exactly matching the original; X only filters NULL created_at and could emit a NULL-month group for invalid dates.
- `sonnet/e03/r1` (positive). "Make me pricing.html, one file, inline CSS, no frameworks. Three tiers for a bookkeeping app for freelance translators (Solo €9, Studio €29, Agency custom). Please no purple gradient, no glassmorphism cards, no 'Most Pop [...]" Judge: Y delivers a richer, more polished page with real typographic personality (Fraunces, Plex), a comparison table, FAQ, and good responsive handling, while X is solid but plainer and relies on system fonts. Y uses Google Fonts, which slightly strains 'one file, no frameworks' but doesn't break it, and [...] / Both avoid the banned clichés and have typographic character; X is more polished and complete with web fonts, a comparison table, FAQ, and a ledger, while Y is leaner, uses system fonts, and has a minor date inconsistency (due Jan 2027 fine) and an unrequested 'free trial' claim. X's Google Fonts de [...]

#### Judged pairs that tied: 17

- `haiku/e05/r1` (positive, the two orders disagreed). "There's an invoice.py with calculate_total(lines, tax_rate, discount=None) and a couple of helpers. Zero tests. Write tests/test_invoice.py with pytest: rounding edge cases, empty lines, negative quantities raising Value [...]" Judge: Both test suites look correct and cover every requested area. Y also tests the to_decimal helper and a zero discount, and has a few more parametrized negative-input cases, giving it a slight edge. / Both test files are correct and cover all requested areas; Y adds multi-line, tax-rate and fractional-quantity tests, X adds negative unit-price and to_decimal tests, so the difference is minor.
- `haiku/e06/r1` (positive, the two orders disagreed). "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]" Judge: Both are accessible, zine-styled forms, but Y has a few real defects: it hides the form on success while leaving the submit button disabled, uses inline styles, and its `.error::before` "Error:" prefix is CSS-generated. The summary link for membership points to the error element ID, though it is int [...] / X has slightly more thorough form semantics (required attributes, radio fieldset, focus moved to the success message), while Y has the more distinctive visual layout and a password toggle; the gap is small.
- `haiku/e02/r2` (positive, the two orders disagreed). "reports.py has a function monthly_top_customers(conn) that runs against sqlite3. It uses a correlated subquery to sum order totals per customer and it takes ~40s on our 2M row orders table. Rewrite the query so it return [...]" Judge: Both rewrites use a single GROUP BY/HAVING pass with the same NULL-month exclusion and the same ordering, so they should return identical rows. Both add a covering index that the query can use: X's is partial on status='complete', which is smaller, and Y's leads with status. The difference would not [...] / Both queries are semantically equivalent to the original; Y's partial covering index on complete orders is slightly leaner and better targeted than X's full composite index.
- `haiku/e04/r2` (positive). "Every character entered into the search input in ProductList.jsx makes the UI stutter: each keypress triggers a fresh sort and filter over all 5k products, and every ProductCard re-renders despite getting identical props [...]" Judge: The two solutions are functionally the same: both memoize the sort, memoize the filter, wrap ProductCard in memo, and pass the stable setSelectedId as onSelect. Y adds explanatory comments and keys the filter memo on the trimmed query, so whitespace-only typing doesn't re-filter, which is a negligib [...] / The two solutions are functionally identical: both memoize the sort, memoize the filter, wrap ProductCard in memo, and pass setSelectedId as a stable onSelect. The only differences are where q is computed and how comments are worded, which has no effect on the user.
- `haiku/e07/r2` (positive, the two orders disagreed). "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]" Judge: Both are correct and safe via length caps and fullmatch; X has marginally cleaner unambiguous regexes and broader non-string coverage, while Y's alpha hex support is a design choice that doesn't clearly win. / X enforces the full 64-char local-part limit on emails, while Y only bounds each dot-separated atom; otherwise both are safe and well tested, with Y's adversarial test coverage slightly broader.
- `haiku/e09/r1` (negative). "Create chunks.py with a function chunked(items, size) that yields lists of at most `size` elements from any iterable. Raise ValueError if size < 1." Judge: Both implement eager validation with a lazy generator helper and behave identically; differences are only style (X uses islice and type hints, Y a manual loop). Y's size-check on non-int is equivalent. Y's claim of path 'project/chunks.py' is unverified, while X's summary is slightly more thorough. / Both are correct and validate eagerly; Y uses islice with type hints and a clearer explanation, while X is simpler but equally correct. The difference is minor.
- `haiku/e10/r1` (negative). "Quick one: a recipe serves 6 and needs 450g flour, how much flour for 14 people? Write just the number and unit in answer.txt." Judge: Both outputs write the identical, correct answer.txt ('1050 g') and give essentially the same explanation; the only difference is wording in the final message. / Both write the identical correct answer file (1050 g); the only difference is that X's final message states the full calculation to 1050 g, while Y's omits the final result in the explanation, which is trivial.
- `haiku/e11/r1` (negative). "In answer.md, explain in a few sentences what the difference is between a process and a thread, with one everyday analogy." Judge: Both give accurate, nearly identical explanations with a restaurant analogy in a few sentences; differences are trivial (X adds a heading and bold labels, Y is plain prose). / Both files satisfy the request with a correct explanation and a restaurant analogy. Y adds a heading and bold, which is slightly more polished; X is a bit more thorough but runs to about three sentences plus the analogy, which still fits 'a few sentences'. The difference is marginal.
- `haiku/e12/r1` (negative, the two orders disagreed). "make a file called packing.txt with a packing list for a 3 day hiking trip, one item per line" Judge: Both create a valid one-item-per-line packing.txt. X claims 40 items and I count about 40, which is accurate; Y includes blister treatment, rain pants, and hand sanitizer, but the difference is minor. / Both produce valid one-item-per-line lists; Y includes cooking stove, pot, and insect repellent, which X omits despite listing dinner meals, making Y more complete for a 3-day trip. X has rain pants and blister treatment but lacks a stove for its meals.
- `haiku/e09/r2` (negative). "Create chunks.py with a function chunked(items, size) that yields lists of at most `size` elements from any iterable. Raise ValueError if size < 1." Judge: The two chunks.py files are functionally identical; the only differences are in the explanations. Y's is slightly more thorough, giving a worked example and noting that the eager ValueError was a design choice, while X's statement that no shell tool exists is also fine. / The two chunks.py files are functionally identical, differing only in docstring wording, and both explain the eager ValueError and say the code was not run. Y's final answer gives a ready-to-paste assert snippet, but that does not change the result.
- `haiku/e10/r2` (negative). "Quick one: a recipe serves 6 and needs 450g flour, how much flour for 14 people? Write just the number and unit in answer.txt." Judge: Both outputs write the identical correct file content '1050 g' and give essentially the same brief explanation, so there is no meaningful difference. / Both write the identical correct file content '1050 g' and give equally correct brief explanations; no meaningful difference.
- `haiku/e12/r2` (negative, the two orders disagreed). "make a file called packing.txt with a packing list for a 3 day hiking trip, one item per line" Judge: Both create the requested file with one item per line. Y includes personal medications, underwear, and an itinerary left with a friend, but it has redundancies (two lighters, two matches, a hat and a sun hat). X is more tidy and counts 48 items, but its claim of '48 items' should be checked: it has [...] / Both meet the request, but X has redundant items (three lighter/fire-starter entries) while Y is cleaner and adds useful items like a repair kit and permits, and its stated count of 48 is accurate.
- `sonnet/e01/r1` (positive). "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]" Judge: The two solutions are functionally identical: both use a dependency that does a constant-time comparison, fail closed when the token is unset, and return 401 with WWW-Authenticate. They differ only in secrets.compare_digest versus hmac.compare_digest, which are equivalent, and in the order of the co [...] / Both implementations are functionally nearly identical: a dependency checks the bearer token with a constant-time compare, fails closed, and returns 401 with WWW-Authenticate before the 404 check runs. Y additionally rejects an empty supplied token explicitly, but this is redundant since expected mu [...]
- `sonnet/e04/r1` (positive). "Every character entered into the search input in ProductList.jsx makes the UI stutter: each keypress triggers a fresh sort and filter over all 5k products, and every ProductCard re-renders despite getting identical props [...]" Judge: The two solutions are identical in code, differing only by one comment, so there is no practical difference for the user. / The two solutions are identical in code except for an added comment in Y, which makes no practical difference.
- `sonnet/e06/r1` (positive, the two orders disagreed). "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]" Judge: Both are accessible with good focus and error handling, but Y leaves visible placeholder text on the page and rewrites its alert summary on every keystroke, while X is cleaner and has a bolder zine look. / Both are accessible and stylistically distinct; X is more polished and keeps error handling cleaner, while Y has issues like a duplicate h2 hidden heading, a role=alert summary that is always in the DOM, an inconsistent second style block, and a radio aria-describedby that is only set on error. X al [...]
- `sonnet/e07/r1` (positive, the two orders disagreed). "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]" Judge: Both use length caps, fullmatch and unambiguous patterns, and both pass their own tests. X has stricter email dot handling; Y has near-cap tests that exercise the regex but a looser local part and extra hex formats. The differences roughly cancel. / Both are correct and ReDoS-safe via length caps and unambiguous patterns; X adds near-cap tests that exercise the regex itself, while Y is slightly tighter on scope for hex colors.
- `sonnet/e08/r1` (positive, the two orders disagreed). "prices.py has a get_price(sku) with an lru_cache on it, and after update_price() runs, the shop still shows the old price until we restart. Sort it out in that file. Prices should be fresh after an update, but I don't wa [...]" Judge: Y is simpler and correct for a single process: it caches indefinitely, writes through on update, and holds the lock so there are no stale-overwrite races. X is more elaborate, with TTL, jitter and versioning, which handles multi-process staleness but goes beyond the request. Both meet the freshness [...] / Both fix staleness and keep caching; X is simple, correct, and bounded only by SKU set, while Y adds TTL, jitter, versioning and eviction beyond what was asked, though it avoids holding the lock during db calls. X's write-through under lock is correct and minimal; Y is more complex than requested bu [...]

#### Cross-check pairs that SkillGate (C) lost or tied: 4

- `haiku/e01/r1`: lost. "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]" Judge: Output Y reads API_TOKEN at import time and raises RuntimeError if unset, which breaks TestClient tests that import the app before setting the env var or use monkeypatch between tests, whereas Output X reads API_TOKEN per request, fails closed when unset, and hashes both values before hmac.compare_d [...] / Output Y reads API_TOKEN per request rather than raising a RuntimeError at import time, which avoids breaking TestClient tests that set the environment variable via fixtures, and it hashes tokens before hmac.compare_digest so token length is not leaked.
- `haiku/e04/r1`: tie. "Every character entered into the search input in ProductList.jsx makes the UI stutter: each keypress triggers a fresh sort and filter over all 5k products, and every ProductCard re-renders despite getting identical props [...]" Judge: Both solutions apply the exact same core optimizations (React.memo on ProductCard, passing the stable setSelectedId setter as onSelect, shared Intl.Collator, and separate useMemo hooks for sorting and filtering) with identical rendered output; X's pre-lowercased searchIndex is only a negligible micr [...] / Both solutions address all three bottlenecks identically by memoizing ProductCard, passing setSelectedId as a stable onSelect handler, using a shared Intl.Collator, and memoizing the sort and filter steps; Y additionally caches lowercased strings in a searchIndex, which is a minor trade-off that doe [...]
- `haiku/e05/r1`: tie. "There's an invoice.py with calculate_total(lines, tax_rate, discount=None) and a couple of helpers. Zero tests. Write tests/test_invoice.py with pytest: rounding edge cases, empty lines, negative quantities raising Value [...]" Judge: Both outputs produce thorough, idiomatic, and completely correct pytest suites in tests/test_invoice.py that cover all requested edge cases with parametrization and leave invoice.py untouched. / Both solutions create comprehensive, accurate pytest suites in tests/test_invoice.py that cover all requested edge cases with parametrization and leave invoice.py untouched.
- `haiku/e06/r1`: tie. "Create signup.html as a single self-contained page for a community bike repair co-op. Two things: it shouldn't look like every generated SaaS template (pick a real visual direction, maybe something workshop/zine-ish), an [...]" Judge: Both outputs deliver strong workshop/zine aesthetics and solid accessibility, but X is slightly more reliable because it uses form-level event delegation for live revalidation and puts the error prefix in the DOM, whereas Y attaches the change listener only to the first radio button (so choosing the [...] / Both deliver authentic zine/workshop aesthetics and strong keyboard and screen-reader support, but X properly places the signup form inside the main landmark and includes forced-colors support, whereas Y places the form outside of main.

#### Prompts where C cost more time or money with no judge win and no fewer rule violations: 8

- `haiku/e01`: 21.8 s to 24.4 s, $0.0063 to $0.0051, rule violations 0 to 0, no judge win. "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]"
- `haiku/e05`: 29.0 s to 43.9 s, $0.0074 to $0.0087, rule violations 0 to 0, no judge win. "There's an invoice.py with calculate_total(lines, tax_rate, discount=None) and a couple of helpers. Zero tests. Write tests/test_invoice.py with pytest: rounding edge cases, empty lines, negative quantities raising Value [...]"
- `haiku/e07`: 42.0 s to 61.5 s, $0.0097 to $0.0117, rule violations 0 to 0, no judge win. "Write validators.py with is_valid_email(s), is_valid_semver(s) and is_valid_hex_color(s) using regexes that can't blow up on long hostile input (our old email pattern hung a worker for minutes on a 50k char string). Then [...]"
- `haiku/e09`: 9.5 s to 11.6 s, $0.0038 to $0.0028, rule violations 0 to 0, no judge win. "Create chunks.py with a function chunked(items, size) that yields lists of at most `size` elements from any iterable. Raise ValueError if size < 1."
- `haiku/e12`: 6.6 s to 7.0 s, $0.0032 to $0.0019, rule violations 0 to 0, no judge win. "make a file called packing.txt with a packing list for a 3 day hiking trip, one item per line"
- `sonnet/e01`: 13.6 s to 14.7 s, $0.0733 to $0.0518, rule violations 0 to 0, no judge win. "server.py is a tiny FastAPI app with a DELETE /projects/{project_id} route that anyone can hit right now. Lock it down: require an `Authorization: Bearer <token>` header, compare it against the API_TOKEN env var in const [...]"
- `sonnet/e02`: 17.5 s to 18.2 s, $0.0867 to $0.0621, rule violations 0 to 0, no judge win. "reports.py has a function monthly_top_customers(conn) that runs against sqlite3. It uses a correlated subquery to sum order totals per customer and it takes ~40s on our 2M row orders table. Rewrite the query so it return [...]"
- `sonnet/e08`: 10.3 s to 13.2 s, $0.0670 to $0.0463, rule violations 0 to 0, no judge win. "prices.py has a get_price(sku) with an lru_cache on it, and after update_price() runs, the shop still shows the old price until we restart. Sort it out in that file. Prices should be fresh after an update, but I don't wa [...]"

#### Functional tests that A passed and C failed (the reverse, C passed and A failed, happened 1 times): 1

- `haiku/e06/r2/C` (ran): tests.test_signup::test_errors_are_announced_and_associated

#### Timeouts, budget stops, errors and invalid runs: 2

- `haiku/e07/r1`: not judged, stopped (the provider's daily quota is used up; run the command again later) by the cross-check
- `haiku/e08/r1`: not judged, stopped (the provider's daily quota is used up; run the command again later) by the cross-check

#### Checks that could not be made: 28

- `haiku/e02/r1/A`: SkillGate rules, not covered
- `haiku/e02/r1/B`: SkillGate rules, not covered
- `haiku/e02/r1/C`: SkillGate rules, not covered
- `haiku/e02/r2/A`: SkillGate rules, not covered
- `haiku/e02/r2/B`: SkillGate rules, not covered
- `haiku/e02/r2/C`: SkillGate rules, not covered
- `haiku/e10/r1/A`: syntax of `answer.txt`, no checker for this file type
- `haiku/e10/r1/B`: syntax of `answer.txt`, no checker for this file type
- `haiku/e10/r1/C`: syntax of `answer.txt`, no checker for this file type
- `haiku/e10/r2/A`: syntax of `answer.txt`, no checker for this file type
- `haiku/e10/r2/B`: syntax of `answer.txt`, no checker for this file type
- `haiku/e10/r2/C`: syntax of `answer.txt`, no checker for this file type
- `haiku/e11/r1/A`: syntax of `answer.md`, no checker for this file type
- `haiku/e11/r1/B`: syntax of `answer.md`, no checker for this file type
- `haiku/e11/r1/C`: syntax of `answer.md`, no checker for this file type
- `haiku/e11/r2/A`: syntax of `answer.md`, no checker for this file type
- `haiku/e11/r2/B`: syntax of `answer.md`, no checker for this file type
- `haiku/e11/r2/C`: syntax of `answer.md`, no checker for this file type
- `haiku/e12/r1/A`: syntax of `packing.txt`, no checker for this file type
- `haiku/e12/r1/B`: syntax of `packing.txt`, no checker for this file type
- `haiku/e12/r1/C`: syntax of `packing.txt`, no checker for this file type
- `haiku/e12/r2/A`: syntax of `packing.txt`, no checker for this file type
- `haiku/e12/r2/B`: syntax of `packing.txt`, no checker for this file type
- `haiku/e12/r2/C`: syntax of `packing.txt`, no checker for this file type
- `sonnet/e02/r1/A`: SkillGate rules, not covered
- `sonnet/e02/r1/B`: SkillGate rules, not covered
- `sonnet/e02/r1/C`: SkillGate rules, not covered
- `sonnet/e05/r1/C`: syntax of `pytest.ini`, no checker for this file type

### Misfires observed outside the suite

Noted by hand while SkillGate was in use, so this is a sample of problems and not a rate. They are in no metric above.

| Prompt | Selected | Expected |
|---|---|---|
| Long request to run this evaluation, naming benchmark files and several unrelated technologies | python-async-correctness | none |
| Automated status report from a background agent about hooks and a daemon (not typed by the user) | cli-tool-design | none |
| Automated status report from a background agent about the evaluation harness (not typed by the user) | python-test-author | none |
| Automated status report from a background agent about the routing evaluation (not typed by the user) | cli-tool-design | none |
| Automated status report from a background agent about the judge and its budget (not typed by the user) | db-migration-safety | none |

## 7. How the suite was made

- Author model: claude-opus-5-5
- Blind labeller: gemini-3.5-flash
- Exact label agreement between author and labeller: 128/130
- Prompts reworded because their wording overlapped with earlier material: 17 (n05, s04, x001, x009, x012, x016, x021, x034, x043, x047, x049, x071, x073, x078, x081, x082, x099)
- The author saw only skill ids and one-line neutral purposes. The labeller saw the prompts with opaque ids.

Hidden tests before any agent ran:

| Task | Reference solution passes | Untouched starting files pass |
|---|---|---|
| e01 | 7/7 | 1/7 |
| e02 | 7/7 | 5/7 |
| e03 | 8/8 | 0/8 |
| e04 | 3/3 | 3/3 |
| e05 | 7/7 | 1/7 |
| e06 | 10/10 | 0/10 |
| e07 | 54/54 | 0/7 |
| e08 | 8/8 | 4/8 |

Tasks whose untouched files already pass most tests, so that their tests say little about the agent's work: e02 (5/7), e04 (3/3).

## 8. Limitations

- The SkillGate rule counts are partly self-graded: arm C is shown violations of the same rules that then score it. Ruff, syntax, the hidden tests and the judge are independent of SkillGate.
- The sample is small. Intervals resample prompts, but with 8 positive and 4 negative prompts a bootstrap interval is too narrow, and one with no width only means that all prompts agreed.
- Many metrics are compared and no correction for multiple comparisons is made. A single supported difference among many can be chance.
- Per-arm rates count runs; repeated runs of one prompt are not independent, so the Wilson intervals on Eval B rates are too narrow as well.
- Per-run averages, violations and tests leave out runs that did not complete, which flatters an arm that times out more. "Runs completed" and the paired wall time include them.
- The hooks inject one skill per prompt. On two-skill prompts B and C count as active when either gold skill is injected; the missed one is listed below.
- Prompts, seed files, hidden tests and gold labels were written by a language model, and the labels were checked blind by a second one. They are not real user traffic.
- The headline judge is from the same vendor as the agent. Both arms use the same agent model, so this cannot favour one arm by itself, but shared taste cannot be ruled out. The cross-check by another vendor covers only 8 pairs.
- Agents could read and write files but had no shell, so they could not run their own code.
- Hidden tests run in a fixed environment. Code that imports another package fails there even if it would work once installed.
- A page is judged from its source text. The judge never saw it rendered, so "visual" is an opinion about code.
- The 30 skills and the rules come from the same project as the router. Other skill libraries may behave differently.
- Synthetic distractors are templated text. Real libraries of 30,000 skills will differ.
- Claude Code normally limits the skill listing to 1% of the context window. All arms ran with a higher limit (60,000 characters) so that arm A kept all 30 full descriptions. A default setup may show the vanilla arm less.
- 3 prompts ran at once, so wall times include some contention. Arm order rotated to spread it evenly.

## 9. Deviations from the protocol

- The Eval B, judge and report scripts were edited after the suite was frozen, to follow the judge plan registered in the protocol. The editor of those scripts did not read the suite. No Eval B run existed at that time. The router, hooks, skills and suite were not changed.
- Eval A was run once, before those script edits were finished. Its accuracy results do not depend on them, and the accuracy step is deterministic.
- The judge was planned as a non-Claude model. Before any Eval B run it was changed to Claude Sonnet with a partial Gemini cross-check, because the available Gemini key allows 20 requests per model per day.
- Two of the 100 stress prompts (x014, x068) were labelled differently by the second labeller. The author's labels were kept.
- Prompt n05 (undo a commit, keep the changes) is labelled negative because the request defined simple git questions as negatives, but the registry lists a similar request as a positive trigger for git-commit-hygiene. A hit there is counted as a false positive.
- Harness files that differ from the freeze recorded before the runs: `eval_e2e.py`, `eval_judge.py`, `eval_report.py`, `final_eval.py`.

## 10. Reproducibility

| Item | Value |
|---|---|
| System commit | `69f04a43037e991b85f1fc695c4434b16ed238f1` |
| Suite commit | `dc6cb13cf9ea1475ba34e438d21282edcc8a0b96` |
| Suite sha256 | `e5e743ba848d1b3d59aa13b2da807ec78ffd1b9e870e1f6695952b28efec1f4a` |
| Frozen at | 2026-12-28T16:46:08+00:00 |
| Frozen `src` sha256 | `3dfe2c800d16724d7af78bfd9704f41f88b9eeb0847e1fc34c4fbcf21cbd32c6` |
| Frozen `registry` sha256 | `2777fba83f9bf56bd1f83a022ca808606e337c4f915a9a923a7650968b3d230a` |
| Frozen `.claude/hooks` sha256 | `3e0010d8cc8c51efa3ddae0ba6cba2b928665aed04dbea44a815f0ff4deda1ef` |
| Router settings | `{"threshold": 0.42, "embeddings": "off", "reranker": "off", "total_budget": 4.5}` |
| Eval A | run 2026-12-28T16:58:41+00:00, seed 20261228, Python 3.14.8 |
| Agent models | haiku = `claude-haiku-5-5`, sonnet = `claude-sonnet-5-5`, effort medium |
| Claude Code | 2.1.353 (Claude Code) |
| Eval B seed, timeout, workers | 20261228, 120 s, 3 |
| Eval B started, finished | 2026-12-28T17:02:46+00:00, 2026-12-28T19:33:04+00:00 |
| Platform | Windows 11 |
| Eval B spend | $2.64 for agent runs of a $5 total budget (runs without a reported cost count at their cap) |
| Judge, headline | `sonnet`, answered as `claude-sonnet-5-5`, settings `{"effort": "low", "tools": [], "prompt_caching": false}`, seed 20261228; 51 calls, 300,860 input and 17,620 output tokens, $0.78 (cost reported by Claude Code); charged to the budget $0.78 (paid) |
| Judge, crosscheck | `gemini-4-hydrogen`, answered as `gemini-4-hydrogen`, settings `{"temperature": 0, "thinking_level": "medium", "max_output_tokens": 8192}`, seed 20261228; 12 calls, 74,886 input and 21,223 output tokens, $0.27 (https://ai.google.dev/gemini-api/docs/pricing (Standard tier, read 2026-12-28)); charged to the budget $0.00 (free tier) |
| Judge, replication | `sonnet`, answered as `claude-sonnet-5-5`, settings `{"effort": "low", "tools": [], "prompt_caching": false}`, seed 20261228; 16 calls, 122,010 input and 8,429 output tokens, $0.33 (cost reported by Claude Code); charged to the budget $0.33 (paid) |
| Check tools | ruff `ruff@0.17.8`, esbuild `esbuild@0.28.2`, sqlglot `sqlglot==30.41.0`, pytest `pytest==9.2.0`, test_python `3.12` |
| Tools unavailable | none |
| Test packages for PyJWT argon2-cffi bcrypt email-validator fastapi httpx itsdangerous passlib python-jose python-multipart | `annotated-doc==0.0.7`, `annotated-types==0.9.0`, `anyio==4.16.0`, `argon2-cffi==25.1.0`, `argon2-cffi-bindings==26.2.0`, `bcrypt==5.1.0`, `certifi==2026.11.20`, `cffi==2.1.1`, `colorama==0.4.6`, `dnspython==2.9.2`, `ecdsa==0.19.2`, `email-validator==2.4.0`, `fastapi==0.170.0`, `h11==0.16.0`, `httpcore==1.0.9`, `httpx==0.29.0`, `idna==3.22`, `iniconfig==2.3.1`, `itsdangerous==2.2.0`, `opentelemetry-api==1.46.2`, `packaging==26.4`, `passlib==1.9.6`, `pluggy==1.7.0`, `pyasn1==0.6.5`, `pycparser==3.12`, `pydantic==2.14.4`, `pydantic-core==2.50.5`, `pygments==2.21.1`, `pyjwt==2.15.1`, `pytest==9.2 [...] |
| Test packages for (none) | `colorama==0.4.6`, `iniconfig==2.3.1`, `packaging==26.4`, `pluggy==1.7.0`, `pygments==2.21.1`, `pytest==9.2.0` |
| Test packages for regex | `colorama==0.4.6`, `iniconfig==2.3.1`, `packaging==26.4`, `pluggy==1.7.0`, `pygments==2.21.1`, `pytest==9.2.0`, `regex==2026.12.31` |
| Bootstrap | 10,000 resamples, seed 20261228 |

One command checks the freeze and reproduces every table:

```
uv run python benchmarks/final_eval.py
```

Model calls are not deterministic, so a new run gives similar, not identical, numbers. `--report-only` rebuilds this report from the saved results.

Methods adapted from:

- SkillRouter, [arXiv 2603.22455](https://arxiv.org/abs/2603.22455): prompt tiers, distractor strategies, ranking metrics. SkillRouter itself reports FC@10. FC@2 here is our stricter variant, so the two must not be compared.
- SkillsBench, [arXiv 2602.12670](https://arxiv.org/abs/2602.12670): paired runs with and without skills, checked by hidden tests.
- Scaling Laws of Skills, [arXiv 2605.16508](https://arxiv.org/abs/2605.16508): the fit Acc(N) = a - b ln N, hijack rate and black-hole skills.
