"""Haiku writes the hidden exam for build requests. build3.json was the first one, now used up. Run once with the v1 .venv."""
import json, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from bench_proc import find_claude  # noqa: E402
from eval_e2e import experiment_env  # noqa: E402
S = 'Vary length from 4 to 60 words. Mix careful writers with hurried ones: typos, no capitals, slang, non-native English. Reply with only a JSON array of strings.'
ASKS = {"bold-full-build": f"Write 24 messages people type to a coding assistant asking it to build something new that has a visible web page: a website, landing page, dashboard, or a small web app with or without a server and database. Use very different businesses, hobbies and purposes, and very different ways of asking. None of them should complain about a generic or AI-made look. {S}",
        None: f"Write 24 messages people type to a coding assistant that mention a website, web page, landing page, dashboard or app but do NOT ask it to build a new one and need no special skill: questions about cost or plans, opinions, thanks, status questions, small talk, telling it to wait, asking what something means, running or opening an existing app. {S}"}
def ask(item):
    with tempfile.TemporaryDirectory() as d:
        p = subprocess.run([find_claude(), "-p", "--model", "haiku", "--effort", "low", "--setting-sources", "project", "--strict-mcp-config", "--tools", "", "--no-session-persistence", "--output-format", "json", "--max-budget-usd", "0.10"],
                           input=item[1], capture_output=True, text=True, encoding="utf-8", cwd=d, env=experiment_env(), timeout=120)
    r = json.loads(p.stdout)
    return [{"prompt": t, "skill": item[0]} for t in json.loads(re.search(r"\[.*\]", r["result"], re.S)[0])], r["total_cost_usd"]
if (HERE / "build_exam.json").exists(): sys.exit("already made")
got = list(ThreadPoolExecutor(2).map(ask, ASKS.items()))
(HERE / "build_exam.json").write_text(json.dumps([x for g, _ in got for x in g], indent=1, ensure_ascii=False), encoding="utf-8")
print([len(g) for g, _ in got], "cost", round(sum(c for _, c in got), 4))
