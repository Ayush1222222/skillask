# Final evaluation protocol (pre-registered)

Written before any evaluation prompt exists. Rules are not changed after the suite is committed; harness bug fixes are listed under "Deviations" in the report.

## Order and freeze
1. Build features and harness, tested only on the old prompts in `benchmarks/bench_tasks.py` and on synthetic fixtures.
2. Commit: the **system commit**. `src/`, `registry/`, router defaults and thresholds are frozen from here.
3. Write, label and check `benchmarks/final_eval_suite.json`. Commit: the **suite commit**. Only then may anything route or run a suite prompt.
4. Run. Every eval script calls `eval_common.verify_freeze()`, which aborts if `src/`, `registry/` or the suite differ from the hashes in `benchmarks/freeze.json`.

No prompt is dropped, edited or relabelled because of a result.

## Suite: `benchmarks/final_eval_suite.json`
```json
{"version": 1, "seed": 20261228, "provenance": {},
 "routing": [{"id": "s01", "category": "single|multi|hard_distractor|negative", "prompt": "", "gold": ["skill-id"], "lures": ["distractor-id"]}],
 "stress":  [{"id": "x001", "category": "single|multi|negative", "prompt": "", "gold": []}],
 "e2e":     [{"id": "e01", "routing_id": "s01", "kind": "build|edit|negative", "prompt": "", "gold": [], "seeds": {"path": "content"},
              "tests": {"path": "content"}, "requires": ["fastapi"], "expect_files": ["pricing.html"]}]}
```
- `routing`: 12 single, 6 multi (exactly 2 gold), 6 hard_distractor (1 gold, at least 1 lure), 6 negative (no gold).
- `stress`: 100 = 66 single (3 per real skill), 14 multi, 20 negative. Reported separately, never pooled with the 30.
- `e2e`: 12 prompts identical to `routing` prompts: 8 positive (at least 2 edits of seed files) and 4 negative. `tests` are hidden from the agent: pytest files, run after the session.
- The author model sees only skill ids and a one-line neutral purpose, with no triggers, descriptions, rules, router code or old prompts. A second isolated model labels all prompts blind. Overlap check: no shared 5-word sequence with registry triggers or any earlier prompt.

## Eval A: `benchmarks/eval_routing.py`
Library sizes N = 30, 300, 3,000, 30,000: the 30 registry skills plus seeded synthetic distractors. Libraries are nested. Strategies follow SkillRouter's Hard tier: same technology/different use, same domain/different problem, over-generalized. Distractors that duplicate a real skill's function are excluded by construction. The generator is written before the suite. Routing uses an empty workspace, reranker and embeddings off.

Systems:
- `skillgate`: the shipped `route()`.
- `flat-description`: BM25 over name + description. `flat-listing`: BM25 over the exact listing text used in Arm A. These are **offline proxies** for flat metadata routing, not Claude Code. They have no abstention, so their FPR is reported as n/a.

Metrics (adapted from SkillRouter, arXiv 2603.22455, and Scaling Laws of Skills, arXiv 2605.16508):
- Ranking, over prompts with gold: Hit@1 (any gold ranked first), Recall@2, MRR@10 (highest-ranked gold), FC@2 (all gold in top 2, multi only).
- Shipped decision: **Acc** = the first selected skill is gold (this is what the hook injects); FC-selected = all gold selected; abstention rate on positives.
- Hijacks = positives where a wrong skill is selected first. Hijack rate = hijacks / positives. Top-3 share = share of hijacks captured by the 3 most frequent wrong skills. Gini over hijack counts across the wrong skills that were picked at least once. Always shown with the error count.
- FPR = negatives with any skill selected, with Wilson 95% intervals. Abstention accuracy = 1 - FPR.
- Slope: OLS fit of Acc(N) = a - b ln N for each system (Acc for SkillGate, Hit@1 for the proxies, and Hit@1 for SkillGate too), with a bootstrap CI for b over prompts (10,000 resamples, seed 20261228). Four sizes only; no extrapolation.
- Latency at each N, p50/p95: in-process warm; fresh hook process; hook process through the daemon; daemon request only; first route with a cold cache. At least 30 samples each (at least 5 for the cold cache). Measured in a separate `--latency` step on an idle machine.

## Eval B: `benchmarks/eval_e2e.py`
12 prompts x 2 runs x 3 arms = 72 runs. Same model, effort, tools and isolation in all arms; arm order rotates.
- **A** vanilla: 30 skills installed with full listings, no hooks.
- **B** router only: `skillgate install --router-only`; no enforcement hooks and no enforcement sentence in the injected text.
- **C** full: routing plus diff-scoped PostToolUse and Stop enforcement.

Models: the **primary** run is Haiku (`haiku`, effort `medium`), 72 runs. A **replication** on Sonnet (`sonnet`, effort `medium`) runs the 8 positive prompts once in all three arms (24 runs), after the primary runs and their judging, within what is left of the budget. Reason, recorded before the suite was written: in a pricing check on two old prompts, vanilla Sonnet loaded the right skill both times and vanilla Haiku did not, so a Haiku-only result could overstate SkillGate's effect. The two models are reported side by side and never pooled. If the budget runs out, the replication is reported as incomplete.

Total budget $5 including judge calls, enforced cumulatively, counting in-flight runs at their cap. Timeout 120 s per run. Timeouts, budget stops and errors are outcomes and are reported; only infrastructure failures (rate limit, network) are rerun, once, and logged.

Activation: A = successful `Skill` calls; B and C = a skill body actually injected. Recall = runs where a gold skill was active / positive runs. FPR = negative runs with any registry skill active.

### Evaluator 1: deterministic
- **SkillGate rules** (its own rule set, so partly self-graded): errors and warnings from the gold skills' rules on changed files, new violations only.
- **Independent checks** (not written for SkillGate): `ruff` (default rules plus S), syntax of every changed file, hidden pytest functional tests, expected files present.

### Evaluator 2: blind pairwise judge
Judges, fixed before the suite commit and before any evaluation run:
- **Headline:** Claude Sonnet through headless `claude -p` with no tools, on every Haiku A/C pair (24 pairs, 48 calls), charged to the $5. It is from the same vendor as the agent. Both arms use the same agent model, so a vendor bias cannot favour one arm by itself, but shared taste cannot be ruled out.
- **Cross-check:** `gemini-4-hydrogen` on the 8 positive Haiku pairs of run 1 (16 calls). The available key is free tier with 20 requests per model per day, so it cannot judge everything. Its result and its agreement with the headline judge are reported next to the headline.
- **Replication pairs:** Claude Sonnet, only with budget left over; otherwise reported as not judged.

The judge compares A with C, paired by prompt and run. It sees the user's prompt, seed files and both final outputs (changed files, or the final answer for negatives), in random anonymous order. It never sees the rules, skills, arms or SkillGate's name. Outputs mentioning SkillGate, hooks or skills are redacted, and redactions counted. Rubric: adherence to intent, correctness, security, visual polish/originality (when relevant). Each pair is judged in both orders, so exactly half the calls are swapped. A pair is a win only if both orders agree; a flip is a tie, and the flip rate is reported. Win/tie/loss with 95% bootstrap CIs resampling prompts, not runs (10,000, seed 20261228). Positives are the headline; negatives are reported separately.

## Failure analysis
Generated from the results by rule, not chosen by hand. It lists every: routing miss, hijack, false positive and partial multi-skill selection at N = 30; Eval B run where a non-gold skill was active or a gold skill was missed; pair where C lost or tied; prompt where C used more time or cost with no judge win and no fewer violations; functional test that A passed and C failed; timeout or error.
