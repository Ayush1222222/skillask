"""Have Haiku write routing prompts, then split them once into dev.json and exam.json. Run with the v1 .venv."""
import json
import random
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

HERE = Path(__file__).parent
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from bench_proc import find_claude  # noqa: E402
from eval_e2e import experiment_env  # noqa: E402

skills = []
for f in sorted((HERE.parent.parent / "registry" / "skills").glob("*.md")):
    d = yaml.safe_load(f.read_text(encoding="utf-8").split("\n---", 1)[0].removeprefix("---"))
    if d.get("kind", "skill") == "skill" and not re.search(r"helper|assistant", d["id"]):
        skills.append((d["id"], d["description"]))
listing = "\n".join(f"- {i}: {t}" for i, t in skills)
STYLE = "Vary length from 4 to 90 words. Mix careful writers with hurried ones: typos, no capitals, slang, non-native English. Never name a skill. Reply with only a JSON array."
ASKS = [("yes", f"""These are skills for a coding assistant:
{listing}

Write 2 messages per skill that a real developer would type where exactly that skill is clearly the right help. Describe the situation in their own words and avoid copying the skill's wording. {STYLE} Items: {{"prompt": "...", "skill": "id"}}""")]
for topic in ("chat during a work session: status questions, approvals, thanks, complaints, changing plans, money and time, going to bed, asking what something means",
              "requests for work that none of the skills covers: business ideas, music, maths homework, travel, spreadsheets by hand, naming, game rules, study plans, buying a laptop, file tidying, git questions with one-line answers",
              "long rambling messages of 40 to 90 words from a non-technical founder talking to a coding assistant, which mention words like test, price, api, key, metric, plan, route, page or release in passing but ask for nothing the skills do"):
    ASKS.append(("no", f"""These are skills for a coding assistant:
{listing}

Write 24 messages that should trigger NONE of these skills: {topic}. {STYLE} Items: {{"prompt": "..."}}"""))


def ask(job):
    kind, text = job
    with tempfile.TemporaryDirectory() as d:
        p = subprocess.run([find_claude(), "-p", "--model", "haiku", "--effort", "low", "--setting-sources", "project", "--strict-mcp-config", "--tools", "",
                            "--no-session-persistence", "--output-format", "json", "--max-budget-usd", "0.10"], input=text, capture_output=True,
                           text=True, encoding="utf-8", cwd=d, env=experiment_env(), timeout=120)
    r = json.loads(p.stdout)
    items = json.loads(re.search(r"\[.*\]", r["result"], re.S)[0])
    return [{"prompt": i["prompt"], "skill": i.get("skill") if kind == "yes" else None} for i in items], r["total_cost_usd"]


if (HERE / "exam.json").exists():
    sys.exit("already made; the split must not change")
with ThreadPoolExecutor(4) as pool:
    got = list(pool.map(ask, ASKS))
known, rng, dev, exam = {i for i, _ in skills}, random.Random(11), [], []
for items, _ in got:
    items = [i for i in items if i["skill"] is None or i["skill"] in known]
    rng.shuffle(items)
    dev += items[::2]
    exam += items[1::2]
for name, rows in (("dev", dev), ("exam", exam)):
    (HERE / f"{name}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(name, len(rows), "with a skill:", sum(r["skill"] is not None for r in rows))
print("cost", round(sum(c for _, c in got), 4))
