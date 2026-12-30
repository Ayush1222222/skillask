# Claims and where they come from

One row per number, or per group of numbers from the same file. Paths are relative to the repository.

**Status**
- **R**: recomputed from saved output for this version of the paper.
- **C**: read from a generated report or result file, and compared with it; not computed again.
- **S**: only in our notes. The scripts exist, but no saved output holds the number. Not used in the paper unless listed here.
- **post hoc**: analysis added while writing the paper, after the results were known.

## Reliability jobs (Sections 4 to 6, Figure 1, Appendix A)

A run is good if every test in its `grade` list is true. Arms: `none` = facts in request, `bare-none` = facts removed, `asked-sonnet`, `bare-ours`, `bare-github`, `bare-advice`.

| Claim | Number | File | Status |
|---|---|---|---|
| Good runs with facts, nine jobs | 35 of 36 (backup 3, others 4) | `evidence/reliable/screen.json`, `evidence/reliable2/screen.json` | R |
| Good runs without facts | 17 of 36 (0, 0, 0, 0, 1, 4, 4, 4, 4) | `evidence/reliable/bare.json`, `evidence/reliable2/bare.json` | R |
| At least 3 of 4 with all facts | 11 of 13 jobs; addresses 0 of 4, rename 3 time-outs of 3 | both `screen.json` | R |
| Exact sign-flip test over nine jobs | p = 0.0625 for differences 4, 4, 4, 4, 3, -1, 0, 0, 0; smallest possible 2/64 = 0.031 | derived | R, post hoc |
| Failures without facts were all in "holds up" | 19 of 19 failing programs, no failed "works" test | both `bare.json` | R, post hoc |
| Programs with a lock, stock and invoices | 8 of 8 with facts, 0 of 8 without | `files` in both `screen.json` and `bare.json`; text search for lock calls or lock files | R, post hoc |
| Asked, held-out | transfer 4 of 4, invoices 3 of 4; the failure is "closed in the middle, started again" | `evidence/reliable2/third.json` | R |
| Asked, development | 4, 4, 4 of 4 | `evidence/reliable/chain2.json` | R |
| Our skill, five jobs | 0, 4, 0, 0, 3 of 4 | `evidence/reliable/bare.json`, `evidence/reliable2/third.json` | R |
| Public skill, five jobs | 0, 0, 0, 0, 2 of 4 | same | R |
| General advice, development jobs | 0 of 12 | `evidence/reliable/bare.json` | R |
| Facts came out in the conversations | 10 of 10, with 1 to 4 questions each; mark was 8 of 10 | `evidence/reliable2/talks.json`, `evidence/reliable2/PLAN.md` | R |
| Fisher test on 1 of 8 against 7 of 8 | p = 0.0101; ignores that runs are grouped | derived | R, post hoc |
| First asking version, Sonnet | stock 0, deliveries 0 (4 time-outs), reminders 2 of 4 | `evidence/reliable/chain.json` | R |
| First asking version, Haiku | 0, 2, 0 of 4 | same | R |
| Runs that touched other folders | 3 set aside (reminders 2, transfer 1); 2 kept in the deliveries row | the 2 kept: `outside` in `chain2.json` and `bare.json` (R). The 3 set aside are not in the public folder. | R / not public |
| Addresses: all lines read correctly | 0 of 6 for each of four ways, 6 of 6 with the file line; 6 of 6 still fail when an encoding changes | `evidence/reliable/addresses.json` | R |
| Removed text and requests | 1 sentence in five jobs, 2 in three, 3 in one | `BARE` in both `jobs.py` | R |
| Test proofs | 14 and 15 reference programs, written with AI help | both `PLAN.md` | C |
| Second grading of 80 saved programs | 80 of 80 the same | `docs/FINDINGS.md`, item 35 | S |
| Full stock request led to a race-condition skill | one pick | pick file not in the public folder; seen by us | not public |

## Method facts (Section 3)

| Claim | File | Status |
|---|---|---|
| Up to 16 or 24 stop points, five copies at once, locks, cut lines | `evidence/reliable2/PLAN.md`, both `holdtests.py` | C |
| No shell; 120 s limit | `evidence/reliable/PLAN.md` (no running of code), `evidence/reliable2/PLAN.md` (120 s) | C |
| At most 4 questions a round and 2 rounds | `src/skillask/brain.py` | C |
| Three faults in the tests, saved runs graded again | `docs/FINDINGS.md`, change log | S |
| Loaded text at most 9,500 characters | `src/skillask/hooks.py` | C |
| At most two held turn ends | `src/skillask/hooks.py` | C |
| 144 runs in the naming test, quality withdrawn | `docs/FINDINGS.md`, item 19c and change log | S |
| The bold skill was longer in vote 3 | `docs/FINDINGS.md`, item 37 | S |

## Sales replay (Section 4, Figure 3; finding 39)

`site/build/evidence/recording.json`, made by `record.py` in the same folder. Counted = 500 minus stock left. Lost = finished without error minus counted.

| Program without the facts | Normal disk: counted / lost / error | Slow disk: counted / lost / error |
|---|---|---|
| 1 | 3 / 4 / 5 | 1 / 0 / 11 |
| 2 | 6 / 3 / 3 | 1 / 0 / 11 |
| 3 | 8 / 3 / 1 | 1 / 2 / 9 |
| 4 | 10 / 2 / 0 | 1 / 1 / 10 |
| **All (of 48)** | **27 / 12 / 9** | **4 / 3 / 41** |

The four programs built after asking: 48 / 0 / 0 on both settings. Status R. One recording per program and setting, one computer, development job.

## Needs test (Table 1)

| Claim | Number | File | Status |
|---|---|---|---|
| Needs met | 23, 98, 100, 100, 84 of 112 (`none`, `brain`, `plain`, `short`, `small`) | `evidence/brain/test.json` | R |
| Distinct needs | 14 people with 4 needs = 56, each in 2 runs | same | R |
| Questions on complete requests | 0 in all 6 runs of every way | same | R |
| Judge against reference labels | 70 of 72 | `evidence/brain/CHANGES.md` | C |
| The wording changed after this test | the current instructions name daily life, added later | `evidence/reliable2/PLAN.md`, `src/skillask/brain_prompt.md` | C |

## Ordinary coding (Section 7, Table 2)

| Claim | Number | File | Status |
|---|---|---|---|
| Table 2, Haiku loading, tests, tokens, time | as printed | `benchmarks/FINAL_PROOF_REPORT.md` | C |
| Table 2, all Sonnet 5.5 cells; Haiku judge 6, 5, 5 | as printed | final report of the evaluation (`benchmarks/FINAL_PROOF_REPORT.md`) | C |
| Haiku, C minus A | input -10,332 [-16,938, -3,664]; output +2,651 [+1,057, +4,619]; time +12.4 s [+5.3, +21.2] | `benchmarks/FINAL_PROOF_REPORT.md` | C |
| Sonnet 5.5, C minus A, input | 56,548 - 39,614 = 16,934 [6,254, 24,992] | `benchmarks/FINAL_PROOF_REPORT.md` | difference R, interval C |
| Label agreement | 128 of 130 | `benchmarks/FINAL_PROOF_REPORT.md`, section 7 | C |
| Weak tasks | untouched files pass 5 of 7 (e02) and 3 of 3 (e04) | `benchmarks/FINAL_PROOF_REPORT.md`, section 7 | C |
| Judges agree | 5 of 6 pairs | `benchmarks/FINAL_PROOF_REPORT.md` | C |
| New messages, later router | 68, 67, 64 of 80 right; 13, 20, 23 of 80 needless; 11 of the 13 on a skill's topic | `evidence/three/exam_old_*.json` | R |
| After the dropped fix | 70, 68, 65 right; 15, 22, 25 needless | `evidence/three/exam_new_*.json` | R |

## Design votes (Section 8, Figure 4)

| Claim | Number | File | Status |
|---|---|---|---|
| Vote 1, bold / none | 5/2, 5/3, 5/3, 5/4, 3/2 | `evidence/frontend_pick/votes.txt`, `key.json` | R |
| Vote 2 | 4/3, 5/2, 5/1 | `evidence/triple/votes.txt`, `key.json` | R |
| Vote 3 | 4/3, 3/2, 4/4; difference 0.67 against a mark of 1.0 | `evidence/pages2/votes.txt`, `key.json`, `PLAN.md` | R |
| Later six projects | 4.17 against 2.50; 5 higher, 1 tie; p = 0.0625 | derived | R, post hoc |
| All eleven | 4.36 against 2.64, +1.73; 10 higher, 1 tie; p = 0.00195 | derived | R; not used as evidence |
| Rank correlation of score and checks, 58 pages | -0.143 (checks), +0.406 (signs of machine-made pages). Pearson: -0.153 and +0.55 | `evidence/frontend_pick/` | R |
| Whole applications fully right | bold 6 of 9, none 8 of 9 | `evidence/triple/RESULTS.md` | R |
| Bold was planned as a weak option | "weak" label | `evidence/frontend_pick/` plan and run files | C |
| Made-up reviews in winning pages | seen in the page source | `evidence/frontend_pick/` | C |

## The current version (Section 9, Figure 5, Table 3)

All in `evidence/custom_questions/`. The rules in `PLAN.md` were hashed in `LOCKED.sha256` before any question was written; there is no independent timestamp.

| Claim | Number | File | Status |
|---|---|---|---|
| Checks passed | 12, 18, 24 of 32 | `results.json` | R |
| Programs that pass all eight | 0 of 12; best 7 of 8 | same | R, post hoc |
| Mark | at least 4 more of 32 than the fixed questions | `PLAN.md` | C |
| Questions and the facts they brought out | length in 4 of 4 sessions, late in 1, most and names in 0; two or three own questions each | `talks.json` | R |
| Loan length made up | 14 days in six programs, 7 in two; 21 in the four that were told | `programs/` | R, post hoc |
| Lock used | 0 of 4 with the request alone, 8 of 8 after questions | `programs/` | R, post hoc |
| Graded again twice | 12, 19, 24 both times; only `fixed` 3, ten at the same moment, changed | `regrade.json` | R, post hoc |
| Sonnet 5.6 asks and matches facts, Haiku 5.5 builds, 400 s, no shell | | `ask.py`, `build.py`, `src/skillask/providers.py` | C |
| How the server works | | `src/skillask/gate.py`, `must_ask.py` | C |

## Router and further tests (Appendices B and C)

| Claim | Number | File | Status |
|---|---|---|---|
| First router, 30 to 30,000 skills | 65, 50, 41, 32 of 80; needless 5, 7, 10, 10 of 20 | `benchmarks/FINAL_PROOF_REPORT.md` | C |
| Later router | 58, 58, 50 of 80; needless 0, 0, 0 of 20 | `benchmarks/eval_routing_v2_results.json` | R |
| Earlier build at 30,000 | 36 of 80; needless 4 of 20 | `benchmarks/eval_routing_v2a_results.json` | R |
| BM25 | short 62, 49, 40, 36; full 66, 63, 60, 55 of 80 | `benchmarks/FINAL_PROOF_REPORT.md` | C |
| Right first but held back | 24, 20, 20 of 104; first choice wrong 6, 10, 19 | `benchmarks/eval_routing_v2_results.json` | R |
| Dropped fix on the studied messages | 74 to 86 of 104 | start value R from the same file; 86 only in `docs/FINDINGS.md` | R / S |
| Naming | 20 of 20 and 0 of 20; 24 of 24 and 2 of 24 | `evidence/three/hint.json`, `evidence/naming/counted.json` | R |
| Eleven projects | 9 and 10 good in both runs; 20 of 22 each; 91 of 91 proofs | `evidence/grade/regrade.json`, `proof.json` | R |
| Everyday tasks | works 75, 75, 70, 71 of 75; holds 158, 167, 148, 155 of 190 | `evidence/general/runs_graded.json` | R |
| Analysis tasks | 41, 31, 44, 31 of 48; 7 of 8 datasets; p = 2/128 = 0.016 | `evidence/hard/main_graded.json` | R |
| Fresh repeat | 43 and 43 of 72 | `evidence/three/repeat_graded.json` | R |
| Bad steps followed | 2 of 36 against 3 of 36 | `evidence/hard/main_graded.json` | R |
| Pages, trouble checks | 31/34, 29/32, 31/32, 34/40, 16/16; 23 of 30 finished in time | `evidence/pages2/graded.json` | R |
| Early test of needless loads | 1 of 38 | `docs/FINDINGS.md` | S |

## Numbers removed or changed since the last draft

| Before | Now | Why |
|---|---|---|
| "one sentence removed" | one to three sentences, all printed in Table 4 | the draft was wrong |
| "112 hidden needs" | 56 needs, 112 checks | each need was counted in two runs |
| First four questions bring something new 72% of the time, later ones 16 to 23% | removed | could not be reproduced; a rough recount gave other values |
| Pooled vote gap +1.8, p = 0.002, in the abstract | +1.73, appendix only | rounding; five of the eleven projects were used to choose the skill |
| Correlations without a name | rank (Spearman) correlations | the Pearson values differ |
| "one blind voter" | the author, labels hidden | the voter is the author |
| "runs that touched other files were set aside" | three were, two were not | the draft was wrong |
| Ablation of text chunks, latency, index size, slopes, hint rate 10 to 15 of 80 | removed | not needed for the claim; some exist only in notes |

## Statements about other papers

All 23 references were opened on 29 December 2026. For SkillsBench, SkillDelta, SkillRet, Ambig-SWE, ClarifyGPT, CONTRA and ReqClarifyBench we read the relevant parts of the full text, and for "What Makes an Agent Skill Effective?" a machine summary of the full page. For the others we read only the abstract page, and the paper repeats only what is stated there.
