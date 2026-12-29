"""Summarise results.json and render PROOF_REPORT.md. Every number here is computed from that file."""
from __future__ import annotations

from math import comb
from statistics import mean

ARMS = ("A", "B")
ARM_NAMES = {"A": "A: vanilla, 30 skills installed", "B": "B: SkillGate hooks"}


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def _mean(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return mean(values) if values else None


def sign_test(b_wins: int, a_wins: int) -> float | None:
    """Exact two-sided sign test on the pairs that differ."""
    n = b_wins + a_wins
    if not n:
        return None
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(b_wins, a_wins) + 1)) / 2**n)


def _activation(runs: list[dict]) -> dict:
    pos = [r for r in runs if r["expected_skill"]]
    neg = [r for r in runs if not r["expected_skill"]]
    fired = [s for r in runs for s in r["activation"]["skills"]]
    hits = sum(r["activation"]["correct"] for r in pos)
    false_pos = sum(bool(r["activation"]["skills"]) for r in neg)
    return {
        "positive_runs": len(pos), "hits": hits, "recall": _ratio(hits, len(pos)),
        "activations": len(fired), "precision": _ratio(hits, len(fired)),
        "negative_runs": len(neg), "false_positive_runs": false_pos,
        "false_positive_rate": _ratio(false_pos, len(neg)),
        "wrong_on_positives": sum(len(r["activation"]["wrong_skills"]) for r in pos),
        "builtin_activations": sum(len(r["activation"]["builtin_skills"]) for r in runs),
    }


def _compare(pairs: list[tuple[float, float]]) -> dict:
    """pairs are (A, B) where lower is better."""
    a_wins, b_wins = sum(a < b for a, b in pairs), sum(b < a for a, b in pairs)
    return {"n": len(pairs), "a_mean": _mean([a for a, _ in pairs]), "b_mean": _mean([b for _, b in pairs]),
            "a_better": a_wins, "b_better": b_wins, "ties": len(pairs) - a_wins - b_wins,
            "p": sign_test(b_wins, a_wins)}


def summarize(results: dict) -> dict:
    runs = results["runs"]
    by_key = {(r["task"], r["rep"], r["arm"]): r for r in runs}
    keys = sorted({(r["task"], r["rep"]) for r in runs})
    pairs = [(by_key[(*k, "A")], by_key[(*k, "B")]) for k in keys if (*k, "A") in by_key and (*k, "B") in by_key]
    both_ok = [(a, b) for a, b in pairs if a["status"] == b["status"] == "ok"]
    scored = [(a, b) for a, b in both_ok if a["violations"]["state"] == b["violations"]["state"] == "scored"]

    out: dict = {"arms": {}, "pairs": len(pairs), "pairs_both_ok": len(both_ok)}
    for arm in ARMS:
        mine = [r for r in runs if r["arm"] == arm]
        ok = [r for r in mine if r["status"] == "ok"]
        statuses: dict[str, int] = {}
        states: dict[str, int] = {}
        for r in mine:
            statuses[r["status"]] = statuses.get(r["status"], 0) + 1
            if r["expected_skill"]:
                states[r["violations"]["state"]] = states.get(r["violations"]["state"], 0) + 1
        out["arms"][arm] = {"runs": len(mine), "statuses": statuses, "scoring_states": states,
                            "activation": _activation(ok), "stop_blocks": sum(r["stop_blocks"] for r in mine),
                            "hook_failures": sum(r["hook_failures"] for r in mine)}

    out["recall_pairs"] = _compare([(1 - a["activation"]["correct"], 1 - b["activation"]["correct"])
                                    for a, b in both_ok if a["expected_skill"]])
    for name in ("errors", "warnings", "lines"):
        out[name] = _compare([(a["violations"][name], b["violations"][name]) for a, b in scored])
    out["errors_per_100_lines"] = _compare(
        [tuple(100 * r["violations"]["errors"] / max(1, r["violations"]["lines"]) for r in p) for p in scored])
    for name in ("total_input_tokens", "output_tokens", "cost_usd", "turns"):
        out[name] = _compare([(a["usage"][name], b["usage"][name]) for a, b in both_ok
                              if a["usage"][name] is not None and b["usage"][name] is not None])
    out["wall_ms"] = _compare([(a["wall_ms"], b["wall_ms"]) for a, b in both_ok])
    out["skill_overhead"] = _compare([(a["skill_overhead"]["total_est"], b["skill_overhead"]["total_est"])
                                      for a, b in both_ok])
    return out


# ---------- formatting ----------

def _num(value, digits: int = 1) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.0f}" if digits == 0 else f"{value:,.{digits}f}"


def _rate(num: int, den: int) -> str:
    return f"{num}/{den} ({num / den:.0%})" if den else "n/a (0 cases)"


def _better(a, b, lower: bool = True) -> str:
    if a is None or b is None:
        return "not comparable"
    if a == b:
        return "tie"
    return "A" if (a < b) == lower else "B"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |"
                              for r in rows])


COMPARED = (  # key, label, digits, unit scale
    ("errors", "Rule errors per run", 1, 1),
    ("warnings", "Rule warnings per run", 1, 1),
    ("errors_per_100_lines", "Rule errors per 100 lines", 2, 1),
    ("lines", "Lines scored per run (size, not quality)", 0, 1),
    ("total_input_tokens", "Input tokens per run, all requests", 0, 1),
    ("output_tokens", "Output tokens per run", 0, 1),
    ("cost_usd", "Cost per run, USD", 4, 1),
    ("turns", "Turns per run", 1, 1),
    ("wall_ms", "Wall time per run, s", 1, 1000),
    ("skill_overhead", "Skill text added to context, est. tokens", 0, 1),
)


def headline_rows(s: dict) -> list[list[str]]:
    a, b = (s["arms"][x]["activation"] for x in ARMS)
    rows = [
        ["Recall (right skill active)", _rate(a["hits"], a["positive_runs"]), _rate(b["hits"], b["positive_runs"]),
         _better(a["recall"], b["recall"], lower=False), f"{a['positive_runs']} / {b['positive_runs']}"],
        ["Precision (activations that were right)", _rate(a["hits"], a["activations"]),
         _rate(b["hits"], b["activations"]), _better(a["precision"], b["precision"], lower=False),
         f"{a['activations']} / {b['activations']}"],
        ["False positives on negative prompts", _rate(a["false_positive_runs"], a["negative_runs"]),
         _rate(b["false_positive_runs"], b["negative_runs"]),
         _better(a["false_positive_rate"], b["false_positive_rate"]), f"{a['negative_runs']} / {b['negative_runs']}"],
        ["Other registry skills on positive prompts", a["wrong_on_positives"], b["wrong_on_positives"],
         _better(a["wrong_on_positives"], b["wrong_on_positives"]) if a["positive_runs"] and b["positive_runs"]
         else "not comparable", f"{a['positive_runs']} / {b['positive_runs']}"],
    ]
    for key, label, digits, scale in COMPARED:
        c = s[key]
        am, bm = (None if c[k] is None else c[k] / scale for k in ("a_mean", "b_mean"))
        better = "-" if key == "lines" else _better(am, bm)
        rows.append([label, _num(am, digits), _num(bm, digits), better, f"{c['n']} pairs"])
    return rows


def console_table(results: dict) -> str:
    rows = [["Metric", "Arm A", "Arm B", "Better", "n"]] + [[str(c) for c in r]
                                                           for r in headline_rows(summarize(results))]
    widths = [max(len(r[i]) for r in rows) for i in range(5)]
    lines = ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows]
    pairs = summarize(results)["pairs_both_ok"]
    return "\n".join([lines[0], "  ".join("-" * w for w in widths), *lines[1:], "",
                      f"'Better' only describes this sample ({pairs} completed pairs). "
                      "PROOF_REPORT.md says which differences the sample supports."])


def _evidence(c: dict, label: str) -> str:
    if not c["n"]:
        return f"- {label}: no comparable pairs, so no conclusion."
    split = f"B better in {c['b_better']}, A better in {c['a_better']}, tied in {c['ties']} of {c['n']} pairs"
    if c["p"] is None:
        return f"- {label}: {split}. No difference was observed."
    if c["p"] >= 0.05:
        return f"- {label}: {split} (sign test p = {c['p']:.2f}). Not enough to conclude either way."
    side = "B" if c["b_better"] > c["a_better"] else "A"
    return f"- {label}: {split} (sign test p = {c['p']:.3f}). This favours {side}."


def render(results: dict) -> str:
    meta, s = results["meta"], summarize(results)
    rows = headline_rows(s)
    a_wins = [r[0] for r in rows if r[3] == "A"]
    a_act, b_act = (s["arms"][x]["activation"] for x in ARMS)
    models = sorted({r["model"] for r in results["runs"] if r.get("model")})
    reg, lat = meta["registry"], results.get("latency")
    out = [
        "# SkillGate A/B benchmark",
        "",
        "Generated by `benchmarks/run_ab.py` from `results.json`. Do not edit by hand.",
        "",
        f"- Finished: {meta.get('finished_at') or 'INCOMPLETE RUN'}",
        f"- Model: {', '.join(models) or 'unknown'} (requested `{meta['model']}`), effort {meta['effort']}",
        f"- Claude Code {meta['claude_version']}, Python {meta['python']}, {meta['platform']}",
        f"- {len(meta['tasks'])} tasks x {meta['reps']} repetition(s) x 2 arms; {len(results['runs'])} runs recorded; "
        f"{meta['timeout_s']} s timeout, ${meta['budget_usd']:g} budget per call",
        f"- Registry: {reg['skills']} skills, digest `{reg['digest']}`",
        f"- Router: embeddings `{meta['router']['embeddings']}`, reranker `{meta['router']['reranker']}`",
        "",
        "## Result",
        "",
        _table(["Metric", "Arm A (vanilla)", "Arm B (SkillGate)", "Better", "n (A / B)"], rows),
        "",
        "Activation uses every completed run. The other rows are means over tasks both arms completed; the rule "
        "rows also need both arms to have produced a file the rules cover.",
        "",
        "**Where the vanilla arm did better:** " + ("; ".join(a_wins) + "." if a_wins else "no metric in this run."),
        "",
        "### What the sample supports",
        "",
        _evidence(s["recall_pairs"], "Right skill active"),
        *[_evidence(s[key], label) for key, label, _, _ in COMPARED if key != "lines"],
        "",
        "A two-sided sign test needs at least 6 pairs that all point the same way to reach p < 0.05. "
        f"This run had {a_act['negative_runs']} (A) and {b_act['negative_runs']} (B) completed negative prompts; "
        "zero false positives in so few cases does not show that the true rate is zero.",
        "",
        "## Run outcomes",
        "",
        "Only `ok` runs are scored. The rest are counted here and left out of every average. "
        "SkillGate's hooks fail open, so a hook failure means that run lost some of its routing or enforcement.",
        "",
    ]
    statuses = ["ok", "timeout", "budget", "error", "invalid"]
    out += [_table(["Arm", "Runs", *statuses, "Stop-hook retries", "Hook failures"],
                   [[ARM_NAMES[x], s["arms"][x]["runs"], *[s["arms"][x]["statuses"].get(k, 0) for k in statuses],
                     s["arms"][x]["stop_blocks"], s["arms"][x]["hook_failures"]] for x in ARMS]), ""]
    states = ["scored", "no_output", "not_covered", "excluded"]
    out += ["Scoring state of the positive runs:", "",
            _table(["Arm", *states], [[ARM_NAMES[x], *[s["arms"][x]["scoring_states"].get(k, 0) for k in states]]
                                      for x in ARMS]), ""]

    out += ["## Per run", ""]
    detail = []
    for r in results["runs"]:
        v, act = r["violations"], r["activation"]
        score = f"{v['errors']} err, {v['warnings']} warn, {v['lines']} lines" if v["state"] == "scored" else v["state"]
        if v.get("seed_errors"):
            score += f" (seed had {v['seed_errors']} err)"
        if v.get("syntax_errors"):
            score += f" (does not parse: {', '.join(v['syntax_errors'])})"
        skills = ", ".join(act["skills"]) or "none"
        if act["builtin_skills"]:
            skills += f" (built-in: {', '.join(act['builtin_skills'])})"
        if act.get("selected_not_injected"):
            skills += f" (routed, not injected: {', '.join(act['selected_not_injected'])})"
        status = r["status"] + (f": {r['status_detail']}" if r["status_detail"] else "")
        detail.append([r["task"], r["rep"], r["arm"], status, r["expected_skill"] or "none", skills, score,
                       f"{r['wall_ms'] / 1000:.1f}"])
    out += [_table(["Task", "Rep", "Arm", "Status", "Expected", "Activated", "Rules", "Seconds"], detail), ""]

    out += ["### Rules broken", ""]
    tally: dict[tuple[str, str], dict[str, int]] = {}
    for r in results["runs"]:
        for item in r["violations"].get("items", []):
            row = tally.setdefault((item["severity"], item["rule"]), {"A": 0, "B": 0})
            row[r["arm"]] += 1
    out += [_table(["Severity", "Rule", "Arm A", "Arm B"],
                   [[sev, rule, n["A"], n["B"]] for (sev, rule), n in sorted(tally.items())])
            if tally else "None in the scored runs.", "", "Counts cover every scored run, including unpaired ones.", ""]

    out += [
        "## Tokens",
        "",
        "Input tokens in the result table are real usage from Claude Code: fresh, cache-write and cache-read tokens "
        "summed over every request in the run. Skill text is estimated at 4 characters per token.",
        "",
        _table(["Skill text", "Est. tokens"], [
            [f"Arm A: names and descriptions of {reg['skills']} skills, always present", _num(reg["listing_tokens_est"], 0)],
            ["Arm A: mean listing plus bodies it actually loaded", _num(s["skill_overhead"]["a_mean"], 0)],
            ["Arm B: mean injected context plus rule feedback from its hooks", _num(s["skill_overhead"]["b_mean"], 0)],
            ["Hypothetical: every skill body in context", _num(reg["all_bodies_tokens_est"], 0)],
        ]),
        "",
        "The last row is not the baseline. Vanilla Claude Code loads descriptions up front and a body only when the "
        "skill is used, so a saving measured against that row is not a saving over vanilla Claude Code. The router "
        "log's `tokens_saved` field uses that hypothetical row.",
        "",
        "## Router latency",
        "",
    ]
    if lat:
        p, i = lat["process_wall_ms"], lat["in_process_ms"]
        out += [_table(["Measure", "n", "p50 ms", "p95 ms", "min", "max"], [
            ["Fresh hook process, end to end", p["n"], _num(p["p50"]), _num(p["p95"]), _num(p["min"]), _num(p["max"])],
            ["Router only, from its own log", i["n"], _num(i["p50"]), _num(i["p95"]), _num(i["min"]), _num(i["max"])],
        ]), "",
            f"{lat['invocations']} invocations made one at a time outside Claude Code, {lat['failures']} failed and "
            f"excluded. The first call, with an empty cache, took {_num(lat['first_call_ms'])} ms. "
            f"{lat['negative_prompts']} used negative prompts, some of which the router rejects almost at once, which "
            "lowers the router-only median. The hook command was started directly, so "
            "any shell Claude Code adds around it is not included."]
    else:
        out += ["Not measured in this run."]
    out += [
        "",
        "## Limitations",
        "",
        "- **Arm B is scored on the rules it is enforced against.** Its hooks run the same verifier with the same "
        "rules when the router picks the expected skill, and block stopping on errors. A lower error count shows that "
        "the enforcement works. It does not show that the output is better by any independent measure.",
        "- **Activation means different things in each arm.** In A the model chose to load a skill. In B a hook "
        "injected it, and the model may still ignore it.",
        "- **The pricing and FastAPI prompts were not held out.** Variants of both were named in the project brief and "
        "used to check the router during development, so recall on them says little about unseen prompts.",
        "- **Few tasks, one author.** The prompts and the skills come from the same project, so the expected skill "
        "is a judgement. An `other skill` is not always a bad choice. Repetitions of one task are not independent, "
        "which makes the sign test optimistic when repetitions are used.",
        "- **The baseline is tuned to be fair, not to be typical.** Its descriptions include each skill's positive "
        "and negative triggers, and eight of the registry's skills are deliberate distractors.",
        "- **Regex and AST rules miss most quality problems.** Zero violations is not proof of good work.",
        "- **Cost and wall time are noisy.** They depend on prompt-cache warmth, arm order and parallel runs. "
        "Arm order alternates between pairs to reduce this.",
        "- **Both arms have no shell** and only the tools listed in `results.json`, so neither can run the code it writes.",
        "",
    ]
    return "\n".join(out)
