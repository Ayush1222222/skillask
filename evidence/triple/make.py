"""One bounded round: the skill-maker writes three rivals. One Claude Sonnet call on the plan, 120 seconds."""
import json, shutil, sys, tempfile, uuid
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "frontend_pick"))
import run as base
body = lambda n: (HERE / "skills" / f"{n}.md").read_text(encoding="utf-8").split("\n---", 1)[1].strip()
ASK = f"""{body('skill-maker')}

# The skill people like

<skill>
{body('bold')}
</skill>

# Evidence

- One person scored finished pages from 1 to 5 for looks, placement and catchiness, without knowing what made them. This skill averaged 4.6. No skill averaged 2.7. A careful, restrained design skill averaged 3.3. They love the big gradient opening, large headings, cards, icons, motion and full pages.
- It is now used for whole small apps: a server.py (Python standard library, SQLite) written in one step and an index.html written in a second step. Each step is cut off at 120 seconds, and nothing counts if that happens. This skill's page step takes 110 to 118 seconds. No skill takes 40 to 83.
- In one app the page called the server in a way the server refused, so a main button did nothing.
- It invents customer reviews, star ratings and numbers such as "4.9 average rating" and shows them as real.
- Small text is often too pale against its background, mostly small coloured labels and text on gradients.
- The model can't run or open anything, so it can only check by reading.

# The goal

One skill whose results are as catchy as this one, work correctly, and hold up in real use: many people at once, bad input, a restart, the server being down, hostile text typed into a field.

Write three files, each under 2600 characters, starting with frontmatter (name, description) and then the skill:
- a.md: the smallest change that fixes the evidence.
- b.md: three short parts (Look, Works, Holds up). It starts by scoring the request from 0 to 3 for each part, in one line, and spends effort to match.
- c.md: a fixed order of work that protects the time limit: what to build first, what to add last, what to check by reading at the end.

Then write notes.md with one prediction for each. Write the files now, without asking anything."""
root = Path(tempfile.mkdtemp(prefix="maker-")); ws = root / "ws"; ws.mkdir(); logs = root / "logs"; logs.mkdir()
cmd = base.claude_command(base.find_claude(), model="sonnet", effort="medium", session_id=str(uuid.uuid4()), budget=0.6)
for f in ("--tools", "--allowedTools"): cmd[cmd.index(f) + 1] = "Write,Read"
p = base.run_bounded(cmd, cwd=ws, env=base.experiment_env(), stdin=ASK, stdout_path=logs / "out", stderr_path=logs / "err", timeout=120)
st = base.parse_stream(logs / "out"); u = base.usage_of(st) or {}
json.dump([{"model": (st.init or {}).get("model"), "timeout": p.timed_out, "wall_s": p.wall_ms / 1000, "charged_usd": float(u.get("cost_usd") or 0.6)}], open(HERE / "maker.json", "w"))
for f in ws.glob("*.md"): shutil.copyfile(f, HERE / "skills" / ("maker_notes.md" if f.stem == "notes" else f"cand_{f.name}"))
print(open(HERE / "maker.json").read(), [f.name for f in ws.glob("*")], (logs / "err").read_text()[:300]); shutil.rmtree(root, ignore_errors=True)
