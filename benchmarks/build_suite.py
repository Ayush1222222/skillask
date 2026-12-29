"""Write the frozen evaluation suite with models that have never seen SkillGate's triggers or router.

Steps: `author` (Claude, no tools, empty folder), `label` (Gemini, blind), `fixtures` (seeds, hidden tests and a
reference solution for the 8 coding tasks), `assemble`. Nothing here routes a prompt or imports the router.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_proc import child_env, find_claude  # noqa: E402

HERE = Path(__file__).resolve().parent
WORK = HERE / "runs" / "suite_work"
AUTHOR_MODEL, LABEL_MODEL = "opus", "gemini-3.5-flash"
SEED = 20261228

# Written for the author and the labeller. Neutral paraphrases; no trigger phrases, rules or routing hints.
PURPOSE = {
    "frontend-deslop": "visual design of web pages and UI so they do not look machine-generated",
    "landing-copy-deslop": "marketing wording on web pages",
    "backend-api-hardening": "security of server-side HTTP endpoints",
    "sql-query-optimizer": "performance of existing SQL queries",
    "react-perf-audit": "runtime performance of React components",
    "python-test-author": "writing automated tests for Python code",
    "dockerfile-hardening": "size and security of container images",
    "github-actions-ci": "CI workflows on GitHub",
    "accessibility-audit": "making web interfaces usable with assistive technology",
    "db-migration-safety": "changing a production database schema without downtime or data loss",
    "python-async-correctness": "bugs in Python asyncio code",
    "typescript-strictness": "type safety in TypeScript code",
    "terraform-review": "infrastructure defined in Terraform",
    "git-commit-hygiene": "commit messages and commit structure",
    "error-handling-observability": "failure handling, logging, metrics and tracing in services",
    "cli-tool-design": "designing command-line programs",
    "technical-docs-writer": "READMEs, guides and reference documentation",
    "regex-safety": "correct and safe regular expressions",
    "caching-strategy": "what to cache, for how long, and how to invalidate it",
    "bash-script-safety": "robust shell scripts",
    "data-pipeline-quality": "correctness of batch data pipelines and ETL",
    "python-refactoring": "restructuring existing Python code without changing behaviour",
}
LURES = {
    "web-helper": "anything about websites", "code-assistant": "any programming task", "css-helper": "general CSS help",
    "api-helper": "general API help", "database-helper": "general database help", "python-helper": "general Python help",
    "writing-assistant": "general writing help", "project-helper": "general project help",
}
CATALOGUE = "\n".join(f"- {k}: {v}" for k, v in PURPOSE.items())
GENERIC = "\n".join(f"- {k}: {v}" for k, v in LURES.items())
RULES = """Write like real developers typing to a coding assistant: varied length, tone, detail and phrasing. Some terse, some
rambling, some with file names, symptoms or numbers. Never write a skill id or name, never say "skill", and do not
just restate a purpose line. Vary the products, stacks and domains; do not reuse a scenario."""

ROUTING_TASK = f"""You are writing a held-out benchmark for a system that decides which specialist skill applies to a request.

Specialist skills:
{CATALOGUE}

Generic catch-all skills (usually the wrong choice):
{GENERIC}

{RULES}

Write exactly 30 prompts:
- 12 "single": exactly one specialist skill clearly applies. Use 12 different skills, and include UI/pricing or landing
  page work, SQL tuning, a FastAPI auth task, React performance and copywriting.
- 6 "multi": exactly two specialist skills are both truly needed, for different parts of the request.
- 6 "hard_distractor": ambiguous or weakly worded; exactly one specialist skill is right, but shared technology or
  domain words pull towards a generic catch-all or a neighbouring specialist. List the generic lures.
- 6 "negative": no skill should apply. Include one small greenfield pure Python helper function, one maths question,
  one programming concept question, one simple git command question, one simple shell command question and one other.

Exactly 8 of the positives (5 single, 2 multi, 1 hard_distractor) must have "e2e": true. These will be run by a coding
agent that can only read and write files (no shell, no network, no database) in under two minutes, so keep them small,
self-contained, and name the exact file or files to create or edit. At least 3 must be edits of existing small files,
which the prompt mentions by name; the rest create files. At least 4 must be Python that can be tested offline with
pytest (FastAPI with TestClient, or sqlite3, are fine). At least 2 must be single-file HTML pages, 1 must involve React
in a .jsx or .tsx file. Exactly 4 negatives must have "e2e": true.

Reply with only a JSON array of 30 objects:
{{"category": "...", "prompt": "...", "gold": ["skill-id"], "lures": ["generic-id"], "e2e": false}}"""

STRESS_SINGLE = f"""Specialist skills for a coding assistant:
{CATALOGUE}

{RULES}

For each of these skills write exactly 3 requests where that skill, and no other in the list, clearly applies:
%s

Make the three very different from each other: one terse, one describing only a symptom or goal in everyday words without
the obvious technical term, one longer with concrete context.
Reply with only a JSON array of objects: {{"category": "single", "prompt": "...", "gold": ["skill-id"]}}"""

STRESS_REST = f"""Specialist skills for a coding assistant:
{CATALOGUE}

{RULES}

Write 14 "multi" requests that truly need exactly two of these skills for different parts (vary the pairs), and 20
"negative" requests where none applies: mix general knowledge, chat, simple coding or tooling questions, small greenfield
code, and requests in technologies or areas outside the list. Several negatives should share vocabulary with the list.
Reply with only a JSON array of 34 objects: {{"category": "multi" or "negative", "prompt": "...", "gold": [...]}}"""

LABEL_TASK = f"""Decide which specialist skills a coding assistant should load for each request.

Specialist skills:
{CATALOGUE}

For each request give the smallest set of skills that is truly needed: zero, one or two. Give zero when a competent
assistant needs no specialist guidance: general questions, simple commands, small new functions.
Reply with only a JSON array of objects {{"id": "...", "gold": [...]}} covering every request.

Requests:
"""

FIXTURE_TASK = """Prepare one offline coding-agent benchmark task. The request below is final and must not change.

Request:
%s

Return only a JSON object:
{"seeds": {"path": "content"},      files that exist before the agent starts; {} if the request creates everything.
 "tests": {"path": "content"},      hidden pytest files, run afterwards in the project root. {} only for tasks with no Python.
 "requires": ["pip-package"],       packages the tests or code need besides pytest (for FastAPI include httpx and
                                    python-multipart). List every library a correct solution could reasonably choose,
                                    not only the reference's: for passwords and tokens include bcrypt, argon2-cffi,
                                    passlib, PyJWT, python-jose, itsdangerous, email-validator.
 "expect_files": ["path"],          files that must exist afterwards, exactly as the request names them.
 "reference": {"path": "content"}}  a complete correct solution (only files created or changed).

Rules: seeds are small, realistic and self-consistent with the request, and contain everything it refers to. For an edit
task the seed must contain the flaw the request describes. Tests check only behaviour that the request states or that any
correct solution must have: never private names, exact error wording or one design choice. They must pass with the
reference and, for edit tasks about behaviour, at least one should fail on the seed. For HTML tasks write tests using only
the Python standard library that check content the request requires. For JSX/TSX tasks tests may check only that the
required files exist and still export what the request needs. Tests must be deterministic, offline and run in seconds."""


def claude_json(prompt: str, model: str = AUTHOR_MODEL) -> object:
    with tempfile.TemporaryDirectory() as empty:
        run = subprocess.run(
            [find_claude(), "-p", "--model", model, "--tools", "", "--setting-sources", "project", "--strict-mcp-config",
             "--no-session-persistence", "--disable-slash-commands", "--output-format", "json", "--max-budget-usd", "3"],
            cwd=empty, env=child_env(), input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=600)
    out = json.loads(run.stdout)
    with (WORK / "calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"model": list(out.get("modelUsage") or {}), "cost_usd": out.get("total_cost_usd")}) + "\n")
    return parse(out["result"])


def parse(text: str) -> object:
    text = re.sub(r"^```\w*\s*|\s*```$", "", text.strip())
    start = min(i for i in (text.find("["), text.find("{")) if i >= 0)
    return json.JSONDecoder().raw_decode(text[start:])[0]


def gemini_json(prompt: str) -> object:
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
    for attempt in range(5):
        request = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{LABEL_MODEL}:generateContent",
            data=json.dumps(body).encode(), headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"],
                                                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=180) as reply:
                data = json.load(reply)
            return parse("".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]))
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 503) or attempt == 4:
                raise RuntimeError(f"labeller failed: HTTP {error.code}") from None
            time.sleep(8 * 2**attempt)
    raise AssertionError


def save(name: str, value: object) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / name).write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8")


def load(name: str):
    return json.loads((WORK / name).read_text(encoding="utf-8"))


def author() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    ids = list(PURPOSE)
    jobs = [ROUTING_TASK, STRESS_REST] + [STRESS_SINGLE % "\n".join(ids[i:i + 11]) for i in (0, 11)]
    with ThreadPoolExecutor(4) as pool:
        routing, rest, *singles = pool.map(claude_json, jobs)
    order = ["single", "multi", "hard_distractor", "negative"]
    routing.sort(key=lambda r: order.index(r["category"]))
    counts: dict[str, int] = {}
    for row in routing:
        letter = row["category"][0]
        counts[letter] = counts.get(letter, 0) + 1
        row["id"] = f"{letter}{counts[letter]:02d}"
    stress = [r for part in singles for r in part] + rest
    for i, row in enumerate(stress, 1):
        row["id"] = f"x{i:03d}"
    save("draft.json", {"routing": routing, "stress": stress})
    print(counts, len(stress), "e2e", sum(bool(r["e2e"]) for r in routing))


def label() -> None:
    draft = load("draft.json")
    rows = draft["routing"] + draft["stress"]
    rows = sorted(rows, key=lambda r: hash_order(r["id"]))
    chunks = [rows[i:i + 44] for i in range(0, len(rows), 44)]
    asks = [LABEL_TASK + json.dumps([{"id": hash_order(r["id"])[:8], "request": r["prompt"]} for r in c], ensure_ascii=False) for c in chunks]
    with ThreadPoolExecutor(3) as pool:
        by_key = {x["id"]: sorted(x["gold"]) for part in pool.map(gemini_json, asks) for x in part}
    # Opaque ids: the real ones (n01, m02) would reveal the category to the labeller.
    labels = {r["id"]: by_key.get(hash_order(r["id"])[:8]) for r in rows}
    save("labels.json", labels)
    for name in ("routing", "stress"):
        bad = [r for r in draft[name] if labels.get(r["id"]) != sorted(r["gold"])]
        print(f"{name}: {len(draft[name]) - len(bad)}/{len(draft[name])} exact agreement")
        for r in bad:
            print(f"  {r['id']} {r['category']} author={r['gold']} labeller={labels.get(r['id'])}\n     {r['prompt'][:400]}")


def hash_order(text: str) -> str:
    import hashlib

    return hashlib.sha256(f"{SEED}:{text}".encode()).hexdigest()


def dedupe() -> None:
    """Have the author reword prompts that share five words with older material or each other, or closely resemble it."""
    import eval_common as common

    draft = load("draft.json")
    rows = {r["id"]: r for r in draft["routing"] + draft["stress"]}
    for round_ in range(6):
        jobs = []
        for r in common.overlap(draft)["prompts"]:
            hits = {h["sequence"] for h in r["shared_sequences"] + r["shared_within_suite"]}
            hits = {h for h in hits if sum(w.isdigit() for w in h.split()) < 3}  # 0.0.0.0/0 is not phrasing
            if hits or r["max_trigram_jaccard"] >= 0.4 or r["names_skill"]:
                jobs.append((r["id"], sorted(hits)))
        print(f"round {round_}: {len(jobs)} to reword", [j[0] for j in jobs])
        if not jobs:
            break
        ask = ("Reword each developer request below so it asks for exactly the same thing in clearly different words. Keep "
               "file names, numbers and technical facts. Never use the listed banned word sequences or close variants. "
               "Where nothing is banned the wording is too common: restructure it and add a small realistic detail. Keep a "
               'natural developer voice. Reply with only a JSON array of {"id", "prompt"}.\n\n')
        body = [{"id": i, "request": rows[i]["prompt"], "banned": banned} for i, banned in jobs]
        for new in claude_json(ask + json.dumps(body, ensure_ascii=False)):
            rows[new["id"]].setdefault("reworded_from", rows[new["id"]]["prompt"])
            rows[new["id"]]["prompt"] = new["prompt"]
        save("draft.json", draft)
    for r in rows.values():
        if "reworded_from" in r:
            print(r["id"], "|", r["prompt"])


def fixtures() -> None:
    tasks = [r for r in load("draft.json")["routing"] if r["e2e"] and r["category"] != "negative"]
    with ThreadPoolExecutor(4) as pool:
        made = list(pool.map(lambda r: claude_json(FIXTURE_TASK % r["prompt"]), tasks))
    save("fixtures.json", {r["id"]: f for r, f in zip(tasks, made)})
    print({r["id"]: {k: list(v) for k, v in f.items()} for r, f in zip(tasks, made)})


def assemble() -> None:
    """Prove the fixtures work (reference passes, seed of an edit task does not), then write the suite."""
    import eval_checks
    import eval_common as common

    draft, labels, made = load("draft.json"), load("labels.json"), load("fixtures.json")
    e2e, notes, ok = [], {}, True
    envs = eval_checks.TestEnvs(WORK / "envs")
    chosen = [r for r in draft["routing"] if r["e2e"]]
    for i, row in enumerate(chosen, 1):
        fixture = made.get(row["id"], {})
        seeds = fixture.get("seeds", {})
        kind = "negative" if row["category"] == "negative" else "edit" if seeds else "build"
        e2e.append({"id": f"e{i:02d}", "routing_id": row["id"], "kind": kind, "prompt": row["prompt"], "gold": row["gold"],
                    "seeds": seeds, "tests": fixture.get("tests", {}), "requires": fixture.get("requires", []),
                    "expect_files": fixture.get("expect_files", [])})
    for task in e2e:
        if not task["tests"]:
            continue
        reference = eval_checks.run_tests(task, made[task["routing_id"]]["reference"], envs)
        seed = eval_checks.run_tests(task, {}, envs)
        good = reference["state"] == "ran" and not reference["failed_ids"]
        ok &= good
        notes[task["id"]] = {"reference": f"{reference['passed']}/{reference['total']}", "untouched": f"{seed['passed']}/{seed['total']}"}
        print(task["id"], task["routing_id"], task["kind"], notes[task["id"]], reference["state"], reference["failed_ids"][:5])
    calls = [json.loads(x) for x in (WORK / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    rows = draft["routing"] + draft["stress"]
    suite = {
        "version": 1, "seed": SEED,
        "provenance": {
            "author_model": sorted({m for c in calls for m in c["model"]}), "labeller_model": LABEL_MODEL,
            "authoring_cost_usd": round(sum(c["cost_usd"] or 0 for c in calls), 4),
            "label_agreement": f"{sum(labels[r['id']] == sorted(r['gold']) for r in rows)}/{len(rows)}",
            "reworded_for_overlap": sorted(r["id"] for r in rows if "reworded_from" in r),
            "fixture_checks": notes,
            "note": "The author saw only skill ids and one-line neutral purposes. The labeller saw the prompts with opaque ids.",
        },
        "routing": [{k: r.get(k, []) for k in ("id", "category", "prompt", "gold", "lures")} for r in draft["routing"]],
        "stress": [{k: r[k] for k in ("id", "category", "prompt", "gold")} for r in draft["stress"]],
        "e2e": e2e,
    }
    if not ok:
        raise SystemExit("a reference solution fails its own tests; nothing was written")
    common.write_json_atomic(common.SUITE, suite)
    print("wrote", common.SUITE.name, suite["provenance"]["label_agreement"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("author", "dedupe", "label", "fixtures", "assemble"))
    {"author": author, "dedupe": dedupe, "label": label, "fixtures": fixtures, "assemble": assemble}[parser.parse_args().step]()
