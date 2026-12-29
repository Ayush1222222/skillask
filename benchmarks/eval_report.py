"""Render FINAL_PROOF_REPORT.md. Every number is computed here from the results files; nothing is typed in.

    python benchmarks/eval_report.py

A missing results file shows up as "not run". Models and prompt sets are never pooled.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_common as common  # noqa: E402

REPORT_NAME = "FINAL_PROOF_REPORT.md"
FILES = {"freeze": "freeze.json", "suite": "final_eval_suite.json", "routing": "eval_routing_results.json",
         "e2e": "eval_e2e_results.json", "checks": "eval_checks_results.json", "judge": "eval_judge_results.json",
         "deviations": "deviations.json", "misfires": "field_misfires.json"}
COMMAND = "uv run python benchmarks/final_eval.py"
ARM_NAMES = {"A": "A: vanilla, 30 skills", "B": "B: router only", "C": "C: full SkillGate"}
RAN = {"ok", "timeout", "budget"}  # the arm was set up correctly and the model worked, even if it did not finish
SYSTEM_NAMES = {"skillgate": "SkillGate", "flat-description": "BM25 on name and description (proxy)",
                "flat-listing": "BM25 on the full listing (proxy)"}
MIN_PROMPTS = 6  # below this even unanimous prompts cannot reach p < 0.05 in an exact two-sided sign test
_TEST_FILE = re.compile(r"(^|/)(tests?/|test_[^/]*$|[^/]*_test\.py$|conftest\.py$)")

PAPERS = """- SkillRouter, [arXiv 2603.22455](https://arxiv.org/abs/2603.22455): prompt tiers, distractor strategies, ranking metrics. SkillRouter itself reports FC@10. FC@2 here is our stricter variant, so the two must not be compared.
- SkillsBench, [arXiv 2602.12670](https://arxiv.org/abs/2602.12670): paired runs with and without skills, checked by hidden tests.
- Scaling Laws of Skills, [arXiv 2605.16508](https://arxiv.org/abs/2605.16508): the fit Acc(N) = a - b ln N, hijack rate and black-hole skills."""


# --- formatting --------------------------------------------------------------------------------

def scrub(text: str) -> str:
    """No local user names or home folders, whoever ran this."""
    text = re.sub(r"(?i)\b[a-z]:[\\/]+users[\\/]+[^\\/\s\"'`|]+", "~", text)
    return re.sub(r"(?i)(?<![\w.])/(?:[a-z]/users|users|home)/[^/\s\"'`|]+", "~", text)


def cell(value: object, limit: int = 220) -> str:
    text = " ".join(str(value).split()).replace("|", "\\|")
    return text if len(text) <= limit else text[:limit].rstrip() + " [...]"


def table(head: list[str], rows: list[list[object]]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(cell(c, 600) for c in row) + " |" for row in rows)]


def pct(value: float | None, digits: int = 0) -> str:
    return "n/a" if value is None else f"{100 * value:.{digits}f}%"


def rate(successes: int, n: int) -> str:
    if not n:
        return "n/a (n = 0)"
    w = common.wilson(successes, n)
    return f"{pct(w['rate'])} ({successes}/{n}; CI {pct(w['low'])} to {pct(w['high'])})"


def num(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def interval(ci: dict | None, show) -> str:
    if not ci or ci["estimate"] is None:
        return "n/a"
    return f"{show(ci['estimate'])} [{show(ci['low'])}, {show(ci['high'])}]"


def wilson_text(w: dict | None) -> str:
    return "n/a" if not w or w["rate"] is None else f"{pct(w['rate'], 1)} ({w['k']}/{w['n']})"


# --- Eval B numbers ----------------------------------------------------------------------------

def run_values(run: dict, check: dict | None) -> dict[str, float | None]:
    """The comparable numbers of one run. None means not measured, never zero."""
    use, tok, act = run.get("usage") or {}, run.get("tokens") or {}, run.get("activation") or {}
    positive = bool(run["gold"])
    out: dict[str, float | None] = {
        "completed": float(run["status"] == "ok"), "recall": float(act["correct"]) if positive and act else None,
        "false_positive": float(bool(act["skills"])) if not positive and act else None,
        "injected": tok.get("injected_est"), "output_tokens": use.get("output_tokens"),
        "input_tokens": use.get("total_input_tokens"), "cost": use.get("cost_usd"),
        "wall": run["wall_ms"] / 1000 if run.get("wall_ms") is not None else None,
        "rule_errors": None, "rule_warnings": None, "ruff": None, "ruff_security": None, "ruff_source": None,
        "syntax_errors": None, "missing_files": None, "tests": None,
    }
    if check and positive:
        if check["rules"]["state"] == "scored":
            out |= {"rule_errors": check["rules"]["errors"], "rule_warnings": check["rules"]["warnings"]}
        if check["ruff"]["state"] == "scored":
            out |= {"ruff": check["ruff"]["new"], "ruff_security": check["ruff"]["security"],
                    "ruff_source": sum(i["count"] for i in check["ruff"]["items"] if not _TEST_FILE.search(i["file"]))}
        out |= {"syntax_errors": check["syntax_errors"], "missing_files": len(check["expected_missing"])}
        tests = check["tests"]
        if tests["state"] not in ("not_applicable", "not_checked"):
            out["tests"] = tests["passed"] / tests["total"]
    return out


# (key, label, format, True if lower is better, or None if neither direction is better by itself)
METRICS = (
    ("completed", "Runs completed", lambda v: f"{100 * v:+.0f} pts", False),
    ("recall", "Gold skill active (positives)", lambda v: f"{100 * v:+.0f} pts", False),
    ("false_positive", "Any skill active (negatives)", lambda v: f"{100 * v:+.0f} pts", True),
    ("rule_errors", "SkillGate rule errors per run", lambda v: f"{v:+.2f}", True),
    ("rule_warnings", "SkillGate rule warnings per run", lambda v: f"{v:+.2f}", True),
    ("ruff", "New ruff findings per run", lambda v: f"{v:+.2f}", True),
    ("ruff_security", "New ruff security findings per run", lambda v: f"{v:+.2f}", True),
    ("ruff_source", "New ruff findings outside test files", lambda v: f"{v:+.2f}", True),
    ("syntax_errors", "Files with syntax errors per run", lambda v: f"{v:+.2f}", True),
    ("missing_files", "Expected files missing per run", lambda v: f"{v:+.2f}", True),
    ("tests", "Hidden tests passed", lambda v: f"{100 * v:+.1f} pts", False),
    ("output_tokens", "Output tokens per run", lambda v: f"{v:+,.0f}", True),
    ("input_tokens", "Input tokens per run, cached included", lambda v: f"{v:+,.0f}", True),
    ("cost", "Cost per run (USD)", lambda v: f"{v:+.4f}", True),
    ("wall", "Wall time per run (s), timeouts at the deadline", lambda v: f"{v:+.1f}", True),
)


class EvalB:
    def __init__(self, e2e: dict, checks: dict | None, judge: dict | None):
        self.e2e, self.checks, self.judge = e2e, (checks or {}).get("runs", {}), judge
        self.runs = {r["key"]: r for r in e2e["runs"]}
        self.tasks = {t["id"]: t for t in e2e["meta"]["tasks"]}
        self._differences: dict[tuple[str, str, str], dict] = {}
        self.values = {k: run_values(r, self.checks.get(k)) for k, r in self.runs.items() if r["status"] in RAN}
        self.finished = {k: v for k, v in self.values.items() if self.runs[k]["status"] == "ok"}

    def is_replication(self, model: str) -> bool:
        return any(p["model"] == model and p["phase"] == "replication" for p in self.e2e["meta"]["phases"])

    def of(self, model: str, arm: str | None = None) -> list[dict]:
        return [r for r in self.e2e["runs"] if r["model_alias"] == model and arm in (None, r["arm"])]

    def planned(self, phase: dict) -> int:
        return len(self.tasks_of(phase)) * phase["runs"] * 3

    def tasks_of(self, phase: dict) -> list[str]:
        return [k for k, t in self.tasks.items() if t["gold"] or not phase.get("positives_only")]

    def differences(self, model: str, one: str, two: str) -> dict[str, dict]:
        """two minus one, paired by prompt and run, averaged within a prompt, intervals over prompts."""
        if (model, one, two) in self._differences:
            return self._differences[model, one, two]
        out = self._differences[model, one, two] = {}
        for key, *_ in METRICS:
            clusters: dict[str, list[float]] = {}
            for r in self.of(model, one):
                first, second = self.values.get(r["key"]), self.values.get(r["key"][:-1] + two)
                if first and second and first[key] is not None and second[key] is not None:
                    clusters.setdefault(r["task"], []).append(second[key] - first[key])
            means = [common.mean(v) for v in clusters.values()]
            out[key] = {**common.cluster_bootstrap(means), "pairs": sum(map(len, clusters.values()))}
        return out

    def judge_of(self, model: str, group: str = "positive") -> dict | None:
        """The Claude judge's summary. A model is in the headline role or in the replication role, never in both."""
        for role in ("headline", "replication"):
            if found := (self.role(role) or {"summary": {}})["summary"].get(model, {}).get(group):
                return found
        return None

    def role(self, name: str) -> dict | None:
        return ((self.judge or {}).get("roles") or {}).get(name)

    def pairs(self, *roles: str) -> list[dict]:
        return [p for name in roles for p in (self.role(name) or {"pairs": []})["pairs"]]


def verdict(ci: dict, lower_better: bool) -> str:
    """better | worse | none | unclear | too few, from the interval and the number of prompts alone."""
    if ci["estimate"] is None:
        return "not measured"
    if ci["clusters"] < MIN_PROMPTS:
        return "too few"
    if ci["estimate"] == ci["low"] == ci["high"] == 0:
        return "none"
    if ci["low"] <= 0 <= ci["high"]:
        return "unclear"
    return "better" if (ci["estimate"] < 0) == lower_better else "worse"


def judge_verdict(j: dict | None) -> str:
    if not j or not j["pairs"]:
        return "not measured"
    net = j["net"]
    if net["clusters"] < MIN_PROMPTS:
        return "too few"
    if net["low"] > 0:
        return "better"
    if net["high"] < 0:
        return "worse"
    return "none" if net["low"] == net["high"] == 0 else "unclear"


def summary_rows(b: EvalB, model: str, routing: dict | None) -> list[list[object]]:
    def ok(arm: str) -> list[dict]:
        return [b.finished[r["key"]] for r in b.of(model, arm) if r["key"] in b.finished]

    def average(key: str, digits: int, arm: str) -> str:
        found = [v[key] for v in ok(arm) if v[key] is not None]
        return f"{num(common.mean(found), digits)} (n = {len(found)})" if found else "not measured"

    def total(key: str, arm: str) -> str:
        found = [v[key] for v in ok(arm) if v[key] is not None]
        return f"{sum(found):g} in {len(found)} runs" if found else "not measured"

    def activation(arm: str, positive: bool) -> str:
        rows = [r for r in b.of(model, arm) if r["status"] in RAN and r["activation"] and bool(r["gold"]) == positive]
        return rate(sum(r["activation"]["correct"] if positive else bool(r["activation"]["skills"]) for r in rows), len(rows))

    def tests(arm: str) -> str:
        found = [c["tests"] for r in b.of(model, arm) if r["status"] == "ok" and (c := b.checks.get(r["key"]))
                 and c["tests"]["state"] not in ("not_applicable", "not_checked")]
        passed, count = sum(t["passed"] for t in found), sum(t["total"] for t in found)
        return f"{passed}/{count} ({pct(passed / count)}) in {len(found)} runs" if count else "not measured"

    def missing(arm: str) -> str:
        found = [c for r in b.of(model, arm) if r["status"] == "ok" and (c := b.checks.get(r["key"])) and c["tests"].get("missing_modules")]
        names = sorted({m for c in found for m in c["tests"]["missing_modules"]})
        return f"{len(found)}" + (f" ({', '.join(names)})" if names else "")

    def judged(arm: str) -> str:
        j = b.judge_of(model)
        if not j or not j["pairs"]:
            return "not judged" if arm != "B" else "not compared"
        if arm == "B":
            return "not compared"
        return f"{interval(j['win_rate' if arm == 'C' else 'loss_rate'], pct)}, {j['pairs']} pairs"

    def crosscheck(arm: str) -> str:
        j = ((b.role("crosscheck") or {}).get("summary") or {}).get(model, {}).get("positive")
        if arm == "B":
            return "not compared"
        if not j:
            return "not planned" if b.is_replication(model) else "not judged"
        return f"{interval(j['win_rate' if arm == 'C' else 'loss_rate'], pct)}, {j['pairs']} of {j['planned']} pairs" if j["pairs"] else "not judged"

    def position(arm: str) -> str:
        j = b.judge_of(model)
        if arm != "C":
            return ""
        return f"{pct(j['position']['x_rate']['rate'])} of {j['position']['decided_calls']} decided calls" if j and j["pairs"] else "not judged"

    def latency(arm: str) -> str:
        found = (((routing or {}).get("latency") or {}).get("sizes") or {}).get("30")
        if arm == "A":
            return "no router"
        warm, hook = (found or {}).get("in_process_warm"), (found or {}).get("hook_fresh_process")
        if not isinstance(warm, dict) or not isinstance(hook, dict):
            return "not run"
        return f"{num(warm['p50'])} / {num(warm['p95'])} ms; as a hook process {num(hook['p50'], 0)} / {num(hook['p95'], 0)} ms"

    def listing(arm: str) -> str:
        rows = [r["tokens"]["listing_est"] for r in b.of(model, arm) if r["status"] == "ok"]
        return num(common.mean(rows), 0) if rows else "not measured"

    def statuses(arm: str) -> str:
        return ", ".join(f"{n} {s}" for s, n in Counter(r["status"] for r in b.of(model, arm)).most_common()) or "none"

    def feedback(arm: str) -> str:
        rows = [r for r in b.of(model, arm) if r["status"] == "ok"]
        mean = common.mean([r["tokens"]["feedback_est"] for r in rows])
        return f"{num(mean, 0)}; {sum(r['stop_blocks'] for r in rows)} blocked stops" if rows else "not measured"

    lines = [
        ("Runs by outcome", statuses), ("Activation recall", lambda a: activation(a, True)),
        ("False positive rate", lambda a: activation(a, False)),
        ("SkillGate rule errors, new", lambda a: total("rule_errors", a)),
        ("SkillGate rule warnings, new", lambda a: total("rule_warnings", a)),
        ("Independent: new ruff findings", lambda a: total("ruff", a)),
        ("Independent: of those, security (S)", lambda a: total("ruff_security", a)),
        ("Independent: ruff, outside test files", lambda a: total("ruff_source", a)),
        ("Independent: files with syntax errors", lambda a: total("syntax_errors", a)),
        ("Independent: expected files missing", lambda a: total("missing_files", a)),
        ("Hidden functional tests passed", tests),
        ("Runs whose code needs a package the tests lack", missing), ("Headline judge (Claude Sonnet) win rate, A against C", judged),
        ("Cross-check judge (Gemini) win rate, A against C", crosscheck),
        ("Headline judge position bias: first output preferred (50% is neutral)", position),
        ("Skill text injected, tokens per run (est.)", lambda a: average("injected", 0, a)),
        ("Skill listing in context, tokens (est.)", listing), ("Hook feedback, tokens per run (est.)", feedback),
        ("Output tokens per run", lambda a: average("output_tokens", 0, a)),
        ("Input tokens per run, cached included", lambda a: average("input_tokens", 0, a)),
        ("Cost per run, USD", lambda a: average("cost", 4, a)), ("Wall time per run, s", lambda a: average("wall", 1, a)),
        ("Warm router latency, p50 / p95", latency),
    ]
    return [[label, *(show(arm) for arm in "ABC")] for label, show in lines]


def scorecard(b: EvalB, model: str) -> list[str]:
    """C against A, sorted by direction. Losses get the same space as wins."""
    diffs = b.differences(model, "A", "C")
    groups: dict[str, list[str]] = {"better": [], "worse": [], "unclear": [], "too few": [], "none": [], "not measured": []}
    for key, label, show, lower in METRICS:
        groups[verdict(diffs[key], lower)].append(
            f"{label}: {interval(diffs[key], show)}" if diffs[key]["estimate"] is not None else label)
    j = b.judge_of(model)
    groups[judge_verdict(j)].append(
        f"Blind judge, C wins minus losses: {interval(j['net'], lambda v: f'{100 * v:+.0f} pts')}" if j and j["pairs"] else "Blind judge")
    names = {"better": "SkillGate (C) did better", "worse": "SkillGate (C) did worse",
             "unclear": "Not supported either way, the interval includes zero", "too few": f"Fewer than {MIN_PROMPTS} prompts, too few to support any claim (estimates only)",
             "none": "No difference in any prompt",
             "not measured": "Not measured"}
    out = []
    for name, items in groups.items():
        out += [f"**{names[name]}**", "", *([f"- {i}" for i in items] or ["- none"]), ""]
    return out


def effect_table(b: EvalB, model: str, one: str, two: str) -> list[str]:
    words = {"better": f"{two} better", "worse": f"{two} worse", "unclear": "not shown", "too few": "too few prompts", "none": "no difference",
             "not measured": "not measured"}
    rows, found = [], b.differences(model, one, two)
    for key, label, show, lower in METRICS:
        d = found[key]
        rows.append([label, interval(d, show), d["clusters"], d["pairs"], words[verdict(d, lower)]])
    return table(["Metric", f"{two} minus {one}, 95% CI", "Prompts", "Pairs", "Supported?"], rows)


# --- failure analysis --------------------------------------------------------------------------

def failures_routing(routing: dict | None, prompts: dict[str, str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"Routing misses (no skill selected)": [], "Hijacks (a wrong skill selected first)": [],
                                 "False positives": [], "Partial multi-skill selections": []}
    for r in (routing or {}).get("rows", []):
        if r["system"] != "skillgate" or r["size"] != 30:
            continue
        chosen, gold = ", ".join(r["selected"]) or "nothing", ", ".join(r["gold"]) or "none"
        line = f"`{r['id']}` ({r['set']}, {r['category']}): selected {chosen}; gold {gold}. \"{cell(prompts.get(r['id'], 'prompt not available'))}\""
        if r["outcome"] == "none":
            out["Routing misses (no skill selected)"].append(line)
        elif r["outcome"] == "hijack":
            out["Hijacks (a wrong skill selected first)"].append(line)
        elif r["outcome"] == "false_positive":
            out["False positives"].append(line)
        elif len(r["gold"]) > 1 and not r["all_gold_selected"]:
            out["Partial multi-skill selections"].append(line)
    return out


def failures_e2e(b: EvalB) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    say = lambda t: f"\"{cell(b.tasks[t]['prompt'])}\""  # noqa: E731

    rows = out["Runs where a non-gold skill was active or a gold skill was missed"] = []
    for r in b.e2e["runs"]:
        act = r["activation"]
        if act and r["status"] in RAN and (act["wrong_skills"] or act["missed_gold"]):
            rows.append(f"`{r['key']}`: active {', '.join(act['skills']) or 'none'}; wrong {', '.join(act['wrong_skills']) or 'none'}; "
                        f"missed {', '.join(act['missed_gold']) or 'none'}. {say(r['task'])}")

    pairs = b.pairs("headline", "replication")
    lost, tied = [], []
    for p in pairs:
        if p["state"] == "judged" and p["outcome"] != "C":
            why = " / ".join(cell(o["reason"], 300) for o in p["orders"])
            note = ", the two orders disagreed" if not p["agreed"] else ""
            (lost if p["outcome"] == "A" else tied).append(f"`{p['pair']}` ({p['group']}{note}). {say(p['task'])} Judge: {why}")
    out["Judged pairs that SkillGate (C) lost"], out["Judged pairs that tied"] = lost, tied
    out["Cross-check pairs that SkillGate (C) lost or tied"] = [
        f"`{p['pair']}`: {'lost' if p['outcome'] == 'A' else 'tie'}. {say(p['task'])} Judge: "
        + " / ".join(cell(o["reason"], 300) for o in p["orders"])
        for p in b.pairs("crosscheck") if p["state"] == "judged" and p["outcome"] != "C"]

    rows = out["Prompts where C cost more time or money with no judge win and no fewer rule violations"] = []
    for phase in b.e2e["meta"]["phases"]:
        for task in b.tasks_of(phase):
            sums = {arm: {"wall": [], "cost": [], "bad": []} for arm in "AC"}
            for rep in range(1, phase["runs"] + 1):
                both = {arm: b.finished.get(f"{phase['model']}/{task}/r{rep}/{arm}") for arm in "AC"}
                if all(both.values()):
                    for arm, v in both.items():
                        sums[arm]["wall"].append(v["wall"])
                        sums[arm]["cost"].append(v["cost"])
                        sums[arm]["bad"].append((v["rule_errors"] or 0) + (v["rule_warnings"] or 0))
            if not sums["A"]["wall"]:
                continue
            a, c = ({k: common.mean([x for x in v if x is not None]) for k, v in sums[arm].items()} for arm in "AC")
            slower = c["wall"] > a["wall"]
            dearer = None not in (a["cost"], c["cost"]) and c["cost"] > a["cost"]
            mine = [p for p in pairs if p["model"] == phase["model"] and p["task"] == task]
            won = any(p.get("outcome") == "C" for p in mine)
            if (slower or dearer) and not won and c["bad"] >= a["bad"]:
                judged = "no judge win" if any(p["state"] == "judged" for p in mine) else "not judged"
                rows.append(f"`{phase['model']}/{task}`: {a['wall']:.1f} s to {c['wall']:.1f} s, ${a['cost'] or 0:.4f} to ${c['cost'] or 0:.4f}, "
                            f"rule violations {a['bad']:g} to {c['bad']:g}, {judged}. {say(task)}")

    rows = out["Functional tests that A passed and C failed"] = []
    gained = 0
    for key, check in b.checks.items():
        if key.endswith("/C") and (other := b.checks.get(key[:-1] + "A")):
            mine, theirs = set(check["tests"].get("passed_ids") or []), set(other["tests"].get("passed_ids") or [])
            gained += len(mine - theirs)
            if theirs - mine:
                missing = check["tests"].get("missing_modules")
                rows.append(f"`{key}` ({check['tests']['state']}): {cell(', '.join(sorted(theirs - mine)), 500)}"
                            + (f"; needs packages the test environment lacks: {', '.join(missing)}" if missing else ""))
    if b.checks:
        out[f"Functional tests that A passed and C failed (the reverse, C passed and A failed, happened {gained} times)"] = \
            out.pop("Functional tests that A passed and C failed")

    extra = b.pairs("crosscheck")
    rows = out["Timeouts, budget stops, errors and invalid runs"] = []
    for r in b.e2e["runs"]:
        if r["status"] != "ok":
            rows.append(f"`{r['key']}`: {r['status']}, {cell(r['status_detail'])}. {say(r['task'])}")
    rows += [f"`{e['key']}`: infrastructure failure at {e['at']}, rerun once ({cell(e['detail'])})" for e in b.e2e["infra_log"]]
    if b.e2e["not_run"]:
        grouped: dict[str, list[str]] = {}
        for n in b.e2e["not_run"]:
            grouped.setdefault(n["reason"], []).append(n["key"])
        rows += [f"Never started ({reason}): {', '.join(f'`{k}`' for k in keys)}" for reason, keys in grouped.items()]
    rows += [f"`{p['pair']}`: not judged, {p['state']} ({cell(p.get('detail', ''))})" + (" by the cross-check" if p in extra else "")
             for p in [*pairs, *extra] if p["state"] != "judged"]
    rows += [f"`{r['key']}`: {r['hook_failures']} hook failures" for r in b.e2e["runs"] if r.get("hook_failures")]

    rows = out["Checks that could not be made"] = []
    for key, c in b.checks.items():
        if c["tests"]["state"] == "not_checked":
            rows.append(f"`{key}`: hidden tests, {cell(c['tests'].get('detail', ''))}")
        if c["ruff"]["state"] == "not_checked":
            rows.append(f"`{key}`: ruff did not run")
        if c["rules"]["state"] in ("not_checked", "not_covered", "no_output"):
            rows.append(f"`{key}`: SkillGate rules, {c['rules']['state'].replace('_', ' ')}")
        rows += [f"`{key}`: syntax of `{f}`, {s.get('detail', '')}" for f, s in c["syntax"].items() if s["state"] == "not_checked"]
    return out


def bullets(groups: dict[str, list[str]], ran: bool) -> list[str]:
    out = []
    for name, rows in groups.items():
        out += [f"#### {name}: {len(rows) if ran else 'not run'}", "", *([f"- {r}" for r in rows] or ["none" if ran else "not run"]), ""]
    return out


# --- sections ----------------------------------------------------------------------------------

def section_routing(routing: dict | None) -> list[str]:
    if not routing or not routing.get("sets"):
        return ["Eval A was not run.", ""]
    out = []
    titles = {"routing": "Frozen suite, 30 prompts", "stress": "Stress set, 100 prompts"}
    for name, part in routing["sets"].items():
        first = next(iter(part["metrics"]["skillgate"].values()))
        out += [f"### {titles.get(name, name)}", "",
                f"{first['n_positive']} prompts with gold ({first['n_multi']} with two), {first['n_negative']} negative.", ""]
        rows = []
        for system, sizes in part["metrics"].items():
            for size, m in sizes.items():
                h = m["hijack"]
                rows.append([SYSTEM_NAMES.get(system, system), f"{int(size):,}", wilson_text(m["acc"]), wilson_text(m["hit1"]),
                             pct(m["recall2"]["estimate"], 1), num(m["mrr10"]["estimate"], 3), wilson_text(m["fc2"]),
                             wilson_text(h), pct(h["top3_share"]), num(h["gini"], 2), wilson_text(m["fpr"])])
        out += table(["System", "N", "Acc (shipped)", "Hit@1", "Recall@2", "MRR@10", "FC@2", "Hijack rate", "Top-3 share of hijacks",
                      "Gini", "False positive rate"], rows)
        gate = part["metrics"]["skillgate"]
        out += ["", "SkillGate's shipped decision also includes staying silent:", "",
                *table(["N", "All gold selected, two-skill prompts", "No skill selected on a positive", "Abstention accuracy on negatives"],
                       [[f"{int(s):,}", wilson_text(m["fc_selected"]), wilson_text(m["abstained_on_positive"]),
                         wilson_text(m["abstention_accuracy"])] for s, m in gate.items()]), ""]
        if part.get("slopes"):
            rows = []
            for label, s in part["slopes"].items():
                gap = s.get("b_minus_skillgate_hit1")
                system, metric = label.rsplit(" ", 1)
                rows.append([SYSTEM_NAMES.get(system, system), {"acc": "Acc", "hit1": "Hit@1"}[metric], num(s["a"], 3),
                             f"{s['b']:+.4f} [{s['b_low']:+.4f}, {s['b_high']:+.4f}]", interval(gap, lambda v: f"{v:+.4f}") if gap else "reference"])
            out += ["Fit of Acc(N) = a - b ln N. A larger b means accuracy falls faster as the library grows.", "",
                    *table(["System", "Metric", "a", "b, 95% CI", "b minus SkillGate's Hit@1 b"], rows), ""]
            for label, s in part["slopes"].items():
                gap = s.get("b_minus_skillgate_hit1")
                if gap:
                    name_ = SYSTEM_NAMES.get(label.rsplit(" ", 1)[0], label)
                    out.append(f"- Against {name_}: " + (
                        "SkillGate's accuracy falls more slowly." if gap["low"] > 0 else "SkillGate's accuracy falls faster."
                        if gap["high"] < 0 else "no supported difference in slope."))
            out.append("")
    out += ["The BM25 systems are offline proxies for routing on flat metadata. They are not Claude Code, and they never abstain, so they have no "
            "false positive rate. For SkillGate, Hit@1 describes the ranking and Acc describes what the hook really injects. "
            "FC@2 and FC-selected are for the two-skill prompts only.", ""]
    if (common.BENCH / "scaling_curve.svg").exists():
        out += ["![Accuracy by library size](scaling_curve.svg)", ""]
    return out


def section_latency(routing: dict | None) -> list[str]:
    latency = (routing or {}).get("latency")
    if not latency:
        return ["Latency was not measured.", ""]
    names = {"in_process_warm": "Router call, warm process", "hook_fresh_process": "Hook, new process per prompt (what Eval B used)",
             "hook_via_daemon": "Hook through the daemon", "daemon_request": "Daemon request only",
             "cold_cache_first_route": "First route, empty index cache"}
    rows = []
    for size, paths in latency["sizes"].items():
        for path, v in paths.items():
            rows.append([names.get(path, path), f"{int(size):,}", *(["-", v, "-", "-"] if isinstance(v, str) else [
                v["n"], num(v["p50"]), num(v["p95"]),
                (json.dumps(v["failures"]) if v["failures"] else "0") + (f"; index incomplete in {v['index_incomplete']}" if v.get("index_incomplete") else "")])])
    return [*table(["Path", "N", "Samples", "p50 ms", "p95 ms", "Failures"], rows), "",
            f"Measured on {latency.get('platform')}, {latency.get('cpu_count')} logical CPUs.", ""]


def section_judge(b: EvalB) -> list[str]:
    if not (b.judge and b.judge.get("roles")):
        return ["No judge was run.", ""]
    titles = {"headline": "Headline", "crosscheck": "Cross-check", "replication": "Replication"}
    out = ["Every pair was judged in both orders. C wins a pair only if both orders prefer it. The headline is the Claude judge on all "
           "primary pairs; the cross-check is a model of another vendor on the positive pairs of run 1.", ""]
    rows, bias, criteria, redacted = [], [], [], []
    for name, title in titles.items():
        role = b.role(name)
        if not role:
            rows.append([title, "", "", "not judged", "", "", "", ""])
            continue
        meta = role["meta"]
        for model, groups in role["summary"].items():
            for group, s in groups.items():
                if not s["planned"]:
                    continue
                rows.append([f"{title}: `{meta['model']}`", model, group, f"{s['pairs']} of {s['planned']} ({s['prompts']} prompts)",
                             f"{s['wins']} / {s['ties']} / {s['losses']}", interval(s["win_rate"], pct), interval(s["tie_rate"], pct),
                             interval(s["loss_rate"], pct)])
                pos = s["position"]
                bias.append([f"{title}: `{meta['model']}`", model, group, f"{pos['x_preferred']}/{pos['decided_calls']} ({pct(pos['x_rate']['rate'])})",
                             f"{s['flips']} ({pct(s['flip_rate'])})", s["disagreements"]])
                if group == "positive":
                    criteria += [[title, model, c, f"{k['wins']} / {k['ties']} / {k['losses']}", interval(k["net"], lambda v: f"{100 * v:+.0f} pts")]
                                 for c, k in s["criteria"].items()]
        red = meta["redactions"]
        redacted.append(f"{title}: A {sum(red['A'].values())}, C {sum(red['C'].values())}")
    out += [*table(["Judge", "Agent model", "Prompts", "Judged pairs", "C win / tie / loss", "Win rate", "Tie rate", "Loss rate"], rows), ""]
    agree = b.judge.get("agreement")
    if agree and agree["pairs"]:
        kappa = "undefined, because chance alone would give full agreement" if agree["kappa"] is None else f"{agree['kappa']:.2f}"
        out += [f"The two judges gave the same outcome on {agree['same']} of {agree['pairs']} pairs ({pct(agree['raw'])}) and opposite winners on "
                f"{agree['opposite']}. Cohen's kappa: {kappa}. With so few pairs kappa is very imprecise.", "",
                *table(["Pair", "Headline", "Cross-check"], [[f"`{d['pair']}`", *({"A": "C lost", "C": "C won", "tie": "tie"}[d[k]] for k in
                                                                                    ("headline", "crosscheck"))] for d in agree["detail"]]), ""]
    else:
        out += ["Agreement between the judges: not measured.", ""]
    controls = (b.role("headline") or {}).get("controls") or {}
    out += ["Sanity controls on the headline judge:", ""]
    out += [f"- {name.replace('_', ' ')}: " + ("passed" if c["passed"] else "not run, " + c["state"] if c["state"] != "judged"
            else "FAILED, so treat the verdicts as unreliable") for name, c in controls.items()] or ["- not run"]
    out += ["", "Position bias. 50% is neutral. A flip means each order preferred a different output; the last column also counts one preference and one tie.", "",
            *table(["Judge", "Agent model", "Prompts", "First output preferred", "Flips", "Orders disagreed"], bias), "",
            "Per criterion, positives only (pairs where both orders said \"not applicable\" are left out):", "",
            *table(["Judge", "Agent model", "Criterion", "C win / tie / loss", "Wins minus losses"], criteria), "",
            f"Phrases redacted because they could reveal the arm. {'; '.join(redacted)}.", ""]
    return out


def section_misfires(misfires: list[dict] | None) -> list[str]:
    if not misfires:
        return ["None recorded.", ""]
    return ["Noted by hand while SkillGate was in use, so this is a sample of problems and not a rate. They are in no metric above.", "",
            *table(["Prompt", "Selected", "Expected"], [[m["prompt_summary"], m["selected"], m["expected"]] for m in misfires]), ""]


def section_provenance(suite: dict | None) -> list[str]:
    source = (suite or {}).get("provenance")
    if not source:
        return ["No provenance recorded.", ""]
    listed = lambda v: ", ".join(map(str, v)) if isinstance(v, list) else str(v)  # noqa: E731
    reworded = source.get("reworded_for_overlap") or []
    out = [f"- Author model: {listed(source.get('author_model', 'not recorded'))}", f"- Blind labeller: {source.get('labeller_model', 'not recorded')}",
           f"- Exact label agreement between author and labeller: {source.get('label_agreement', 'not recorded')}",
           f"- Prompts reworded because their wording overlapped with earlier material: {len(reworded)}" + (f" ({listed(reworded)})" if reworded else "")]
    if source.get("note"):
        out.append(f"- {cell(source['note'], 600)}")
    checks = source.get("fixture_checks") or {}
    if not checks:
        return [*out, "- Fixture checks: not recorded", ""]
    weak = []
    for task, c in checks.items():
        passed, total = map(int, c["untouched"].split("/"))
        if total and passed / total > 0.5:
            weak.append(f"{task} ({c['untouched']})")
    out += ["", "Hidden tests before any agent ran:", "", *table(["Task", "Reference solution passes", "Untouched starting files pass"],
                                                               [[t, c["reference"], c["untouched"]] for t, c in checks.items()]), "",
            "Tasks whose untouched files already pass most tests, so that their tests say little about the agent's work: "
            + (", ".join(weak) or "none") + ".", ""]
    return out


def limitations(b: EvalB | None, routing: dict | None) -> list[str]:
    out = [
        "The SkillGate rule counts are partly self-graded: arm C is shown violations of the same rules that then score it. Ruff, syntax, the hidden tests and the judge are independent of SkillGate.",
        "The sample is small. Intervals resample prompts, but with 8 positive and 4 negative prompts a bootstrap interval is too narrow, and one with no width only means that all prompts agreed.",
        "Many metrics are compared and no correction for multiple comparisons is made. A single supported difference among many can be chance.",
        "Per-arm rates count runs; repeated runs of one prompt are not independent, so the Wilson intervals on Eval B rates are too narrow as well.",
        "Per-run averages, violations and tests leave out runs that did not complete, which flatters an arm that times out more. \"Runs completed\" and the paired wall time include them.",
        "The hooks inject one skill per prompt. On two-skill prompts B and C count as active when either gold skill is injected; the missed one is listed below.",
        "Prompts, seed files, hidden tests and gold labels were written by a language model, and the labels were checked blind by a second one. They are not real user traffic.",
        "The headline judge is from the same vendor as the agent. Both arms use the same agent model, so this cannot favour one arm by itself, but shared taste cannot be ruled out. The cross-check by another vendor covers only 8 pairs.",
        "Agents could read and write files but had no shell, so they could not run their own code.",
        "Hidden tests run in a fixed environment. Code that imports another package fails there even if it would work once installed.",
        "A page is judged from its source text. The judge never saw it rendered, so \"visual\" is an opinion about code.",
        "The 30 skills and the rules come from the same project as the router. Other skill libraries may behave differently.",
        "Synthetic distractors are templated text. Real libraries of 30,000 skills will differ.",
    ]
    if b:
        meta = b.e2e["meta"]
        out.append(f"Claude Code normally limits the skill listing to 1% of the context window. All arms ran with a higher limit "
                   f"({meta['listing_char_budget']:,} characters) so that arm A kept all 30 full descriptions. A default setup may show the vanilla arm less.")
        out.append(f"{meta['workers']} prompts ran at once, so wall times include some contention. Arm order rotated to spread it evenly.")
    if routing and routing.get("official") is False:
        out.append("Eval A was run with other library sizes than the protocol's.")
    return [f"- {x}" for x in out]


def automatic_deviations(b: EvalB | None, freeze: dict | None) -> list[str]:
    out = []
    if b:
        meta = b.e2e["meta"]
        found = [(p["phase"], p["model"], p["runs"]) for p in meta["phases"]]
        if found != [("primary", "haiku", 2), ("replication", "sonnet", 1)] or meta["effort"] != "medium" \
                or [p.get("positives_only", False) for p in meta["phases"]] != [False, True]:
            out.append(f"Eval B ran {found} at effort {meta['effort']}, not the protocol's phases.")
        for name, (provider, model) in {"headline": ("claude", "sonnet"), "crosscheck": ("gemini", "gemini-4-hydrogen"),
                                        "replication": ("claude", "sonnet")}.items():
            role = b.role(name)
            if role and (role["meta"]["provider"], role["meta"]["model"]) != (provider, model):
                out.append(f"The {name} judge was {role['meta']['model']}, not {model}.")
    changed = [name for name, digest in ((freeze or {}).get("harness_files") or {}).items()
               if not (common.BENCH / name).exists() or common.sha256_file(common.BENCH / name) != digest]
    if changed:
        out.append(f"Harness files that differ from the freeze recorded before the runs: {', '.join(f'`{c}`' for c in changed)}.")
    if freeze and freeze.get("library_generator_as_frozen") is False:
        out.append("The generator of the synthetic distractor skills (`benchmarks/eval_library.py`) was changed after the system commit.")
    return out


def render(data: dict) -> str:
    e2e, routing, judge, freeze = data.get("e2e"), data.get("routing"), data.get("judge"), data.get("freeze")
    b = EvalB(e2e, data.get("checks"), judge) if e2e else None
    prompts = {r["id"]: r["prompt"] for part in ("routing", "stress") for r in (data.get("suite") or {}).get(part, [])}
    out = ["# SkillGate: final evaluation", ""]
    if b and b.e2e["meta"].get("fixture"):
        out += ["> **FIXTURE DATA.** Made from old prompts to test the harness. Not an evaluation result.", ""]
    out += ["Arm A is vanilla Claude Code with 30 installed skills. Arm B is SkillGate's router without enforcement. Arm C is full SkillGate. "
            "All arms use the same model, effort, tools, prompts and isolation. The protocol was fixed before any evaluation run "
            "(`docs/EVAL_PROTOCOL.md`).", "", "## 1. Executive summary", ""]
    if not b:
        out += ["Eval B was not run.", ""]
    else:
        for phase in b.e2e["meta"]["phases"]:
            model, done, planned = phase["model"], b.of(phase["model"]), b.planned(phase)
            exact = ", ".join(sorted({r["model"] for r in done if r.get("model")})) or "no completed run"
            ok = sum(r["status"] == "ok" for r in done)
            out += [f"### {phase['phase'].capitalize()}: {model} (`{exact}`), effort {b.e2e['meta']['effort']}", "",
                    f"{len(b.tasks_of(phase))} {'positive ' if phase.get('positives_only') else ''}prompts x {phase['runs']} run{'s' if phase['runs'] != 1 else ''} x 3 arms = {planned} runs planned, {len(done)} made, {ok} completed.", ""]
            if len(done) < planned:
                out += [f"> **INCOMPLETE:** {planned - len(done)} of {planned} runs were never made. Read this {phase['phase']} as partial evidence.", ""]
            if not done:
                continue
            out += [*table(["Metric", *ARM_NAMES.values()], summary_rows(b, model, routing)), ""]
            out += [f"#### {model}: what the paired comparison of C with A supports", "",
                    "C minus A on the same prompt and run, with a 95% bootstrap interval over prompts. A result counts as better or worse only "
                    f"if its interval excludes zero and it covers at least {MIN_PROMPTS} prompts.", "", *scorecard(b, model)]
        out += ["Rates come with Wilson 95% intervals. Violations, tests and token figures cover completed runs only; every other outcome is listed in section 6. "
                "Token estimates are characters / 4.", ""]
    out += ["## 2. Routing accuracy as the library grows (Eval A)", "", *section_routing(routing), "## 3. Router latency", "", *section_latency(routing)]
    out += ["## 4. Which part of SkillGate does what (Eval B)", ""]
    if b:
        for phase in b.e2e["meta"]["phases"]:
            if not b.of(phase["model"]):
                continue
            out += [f"### {phase['model']}: routing effect, B against A", "", *effect_table(b, phase["model"], "A", "B"), "",
                    f"### {phase['model']}: enforcement effect, C against B", "", *effect_table(b, phase["model"], "B", "C"), "",
                    f"### {phase['model']}: total effect, C against A", "", *effect_table(b, phase["model"], "A", "C"), ""]
    else:
        out += ["Eval B was not run.", ""]
    out += ["## 5. Blind pairwise judges, A against C", "", *(section_judge(b) if b else ["The judge was not run.", ""])]
    out += ["## 6. Failures and negative results", "", "Generated by the protocol's rules from the results files. The lists are complete.", "",
            "### Eval A at N = 30, SkillGate", "", *bullets(failures_routing(routing, prompts), bool(routing and routing.get("rows"))), "### Eval B", ""]
    out += bullets(failures_e2e(b), True) if b else ["Eval B was not run.", ""]
    out += ["### Misfires observed outside the suite", "", *section_misfires(data.get("misfires")),
            "## 7. How the suite was made", "", *section_provenance(data.get("suite")),
            "## 8. Limitations", "", *limitations(b, routing), "", "## 9. Deviations from the protocol", ""]
    out += [f"- {d}" for d in [*(data.get("deviations") or []), *automatic_deviations(b, freeze)]] or ["None recorded."]
    out += ["", "## 10. Reproducibility", ""]
    rows: list[list[object]] = []
    if freeze:
        rows += [["System commit", f"`{freeze['git']['system_commit']}`"], ["Suite commit", f"`{freeze['git']['suite_commit']}`"],
                 ["Suite sha256", f"`{freeze['suite_sha256']}`"], ["Frozen at", freeze["created_at"]],
                 *([f"Frozen `{tree}` sha256", f"`{v['sha256']}`"] for tree, v in freeze["trees"].items()),
                 ["Router settings", f"`{json.dumps(freeze['router_config'])}`"]]
    else:
        rows.append(["Freeze", "none: these results are not tied to a commit"])
    if routing:
        rows.append(["Eval A", f"run {routing.get('created_at')}, seed {routing.get('seed')}, Python {routing.get('python')}"])
    if b:
        meta, spend = b.e2e["meta"], b.e2e["spend"]
        rows += [["Agent models", ", ".join(f"{p['model']} = `{', '.join(sorted({r['model'] for r in b.of(p['model']) if r.get('model')})) or 'not run'}`"
                                              for p in meta["phases"]) + f", effort {meta['effort']}"],
                 ["Claude Code", meta["claude_version"]], ["Eval B seed, timeout, workers", f"{meta['seed']}, {meta['timeout_s']} s, {meta['workers']}"],
                 ["Eval B started, finished", f"{meta['started_at']}, {meta.get('finished_at')}"], ["Platform", meta["platform"]],
                 ["Eval B spend", f"${spend['runs_usd']:.2f} for agent runs of a ${spend['limit_usd']:g} total budget (runs without a reported cost count at their cap)"]]
    for name, role in ((judge or {}).get("roles") or {}).items():
        m = role["meta"]
        price = f"${m['list_price_usd']:.2f} ({m['price_source']})" if m["price_known"] else "price unknown"
        rows.append([f"Judge, {name}", f"`{m['model']}`, answered as {', '.join(f'`{v}`' for v in m['model_versions']) or 'nothing'}, settings "
                     f"`{json.dumps(m['settings'])}`, seed {m['seed']}; {m['calls_used']} calls, {m['tokens_in']:,} input and "
                     f"{m['tokens_out']:,} output tokens, {price}; charged to the budget ${m['charged_usd']:.2f} ({m['billing']})"])
    if data.get("checks"):
        m = data["checks"]["meta"]
        rows += [["Check tools", ", ".join(f"{k} `{v}`" for k, v in m["versions"].items())],
                 ["Tools unavailable", ", ".join(k for k, v in m["tools"].items() if v != "available") or "none"],
                 *([f"Test packages for {key}", ", ".join(f"`{p}`" for p in pins)] for key, pins in data["checks"]["environments"].items())]
    rows.append(["Bootstrap", f"{common.RESAMPLES:,} resamples, seed {common.SEED}"])
    out += [*table(["Item", "Value"], rows), "", "One command checks the freeze and reproduces every table:", "", "```", COMMAND, "```", "",
            "Model calls are not deterministic, so a new run gives similar, not identical, numbers. `--report-only` rebuilds this report from the saved results.", "",
            "Methods adapted from:", "", PAPERS, ""]
    return scrub("\n".join(out))


def judge_line(j: dict | None) -> str:
    if not j or not j["pairs"]:
        return "not judged"
    return (f"win {interval(j['win_rate'], pct)}, tie {interval(j['tie_rate'], pct)}, loss {interval(j['loss_rate'], pct)} "
            f"({j['pairs']} of {j['planned']} pairs, {j['prompts']} prompts)")


def console(data: dict) -> str:
    """The executive summary and the judge's win rate, for the terminal."""
    if not data.get("e2e"):
        return "Eval B was not run."
    b = EvalB(data["e2e"], data.get("checks"), data.get("judge"))
    out = []
    for phase in b.e2e["meta"]["phases"]:
        model, done = phase["model"], b.of(phase["model"])
        out += ["", f"{phase['phase'].upper()}: {model}, {len(done)} of {b.planned(phase)} runs" + (" (INCOMPLETE)" if len(done) < b.planned(phase) else "")]
        if done:
            out += table(["Metric", *ARM_NAMES.values()], summary_rows(b, model, data.get("routing")))
        j = b.judge_of(model)
        out.append("Headline judge, C against A: " + judge_line(j))
        if not b.is_replication(model):
            out.append("Cross-check judge, C against A: " + judge_line((((b.role("crosscheck") or {}).get("summary") or {}).get(model) or {}).get("positive")))
    return scrub("\n".join(out))


def load(folder: Path) -> dict:
    data = {}
    for name, file in FILES.items():
        path = folder / file
        data[name] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if data["deviations"] is not None and not (isinstance(data["deviations"], list) and all(isinstance(d, str) for d in data["deviations"])):
        raise ValueError("deviations.json must be a list of strings")
    # Results of different inputs must not end up in one report.
    e2e, checks, judge, routing = data["e2e"], data["checks"], data["judge"], data["routing"]
    expected = (data["freeze"] or {}).get("suite_sha256")
    for label, value in (("Eval B", ((e2e or {}).get("meta") or {}).get("suite_sha256")),
                         ("Eval A", ((routing or {}).get("freeze") or {}).get("suite_sha256"))):
        if expected and value and value != expected:
            raise ValueError(f"{label} results belong to another suite than freeze.json")
    known = {r["key"] for r in (e2e or {}).get("runs", [])}
    if checks and set(checks["runs"]) - known:
        raise ValueError("the checks belong to other Eval B results; run eval_checks.py again")
    if judge and {p["pair"] for role in judge["roles"].values() for p in role["pairs"] if p["state"] == "judged"} - {k[:-2] for k in known}:
        raise ValueError("the judge results belong to other Eval B results; run eval_judge.py again")
    return data


def write(folder: Path) -> dict:
    data = load(folder)
    target = folder / REPORT_NAME
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(render(data), encoding="utf-8", newline="\n")
    os.replace(temp, target)
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=common.BENCH, help="folder with the results files")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        data = write(args.out_dir.resolve())
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(console(data))
    print(f"\nWrote {args.out_dir / REPORT_NAME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
