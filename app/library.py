"""Makes src/skillask/library.json, the list of skills from other people's collections: python library.py <folder>

<folder> holds a copy of each repo below, as owner__name. Only a name, a short description, a link and the licence go in
the list. The text of a skill stays where it is, and is read from that exact version when somebody picks it.
"""
import json, re, subprocess, sys
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from router.sanitizer import sanitize_line  # noqa: E402

# repo, licence, stars on 30 December 2026, which folders. Only collections with a licence that allows this.
SOURCES = [
    ("anthropics/skills", "Apache-2.0", 213669, r"^skills/"),
    ("addyosmani/agent-skills", "MIT", 127521, r""),
    ("obra/superpowers", "MIT", 345847, r""),
    ("Jeffallan/claude-skills", "MIT", 12847, r""),
    ("wshobson/agents", "MIT", 44274, r""),
    ("vercel-labs/agent-skills", "MIT", 36545, r""),
    ("coreyhaines31/marketingskills", "MIT", 69628, r""),
    ("alirezarezvani/claude-skills", "MIT", 31781, r"^(engineering(-team)?/(skills/)?[^/]+/(skills/[^/]+/)?SKILL\.md$|markdown-html/)"),
]
# About the agent itself, how a team works with agents, or tools that few have: not know-how for a job.
SKIP = re.compile(r"agent-(launch|hub|harness|memory|run|regress)|coding-agent|using-|superpower|subagent|parallel-agent|worktree|skill-?(creator|forge|tester|security)|writing-skills|template-skill|"
                  r"academy|nudge|^cs-|caveman|karpathy|hivemind|behuman|self-improv|claude-coach|grill|handoff|team-(comm|comp)|multi-reviewer|parallel-feature|task-coord|track-manage|context-driven|"
                  r"block-no-verify|protect-mcp|governance|signed-audit|superself|ship-mate|plugin-eval|hermes|dgx|spark-(env|mem|train)|marketing-council|loop|the-fool|figure-view|autoresearch|llm-wiki|"
                  r"executing-plans|playwright-pro|agenthub|self-improving|session-guard|self-eval|skill-retro|skillopt|engineering-(advanced-)?skills|tc-tracker|review-agent|shot-sheet|checkpoint-promo|markdown-html-orch|collab-proof|write-a-skill|persona|minimalist|human-gate|code-tour|hads|grounded-vault|^scan$|receiving-code|requesting-code|finishing-a|interview-me|context-engineering|slack-gif|internal-comms|brand-guidelines|playwright-recording|spec-miner", re.I)


def main(copies: Path) -> None:
    listed, names = [], set()
    for repo, licence, stars, where in SOURCES:
        folder = copies / repo.replace("/", "__")
        commit = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        for file in sorted(folder.rglob("SKILL.md")):
            path, text = file.relative_to(folder).as_posix(), file.read_text(encoding="utf-8", errors="replace")
            head = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", text, re.S)
            if not head or not re.search(where, path) or path.startswith("."):
                continue
            try:
                meta = yaml.safe_load(head[1])
            except yaml.YAMLError:
                continue
            name, about = (sanitize_line(str(meta.get(k) or ""), n) for k, n in (("name", 80), ("description", 260))) if isinstance(meta, dict) else ("", "")
            own = str(meta.get("license") or "") if isinstance(meta, dict) else ""
            if repo == "anthropics/skills" and "Apache" not in ((file.parent / "LICENSE.txt").read_text(encoding="utf-8")[:200] if (file.parent / "LICENSE.txt").exists() else ""):
                continue
            if repo == "vercel-labs/agent-skills" and own.strip("\"'") != "MIT":
                continue
            key = re.sub(r"[^a-z0-9]", "", name.lower())
            if not name or len(about) < 40 or not 1200 <= len(head[2]) <= 60_000 or SKIP.search(name) or SKIP.search(path.rsplit("/", 1)[0]) or key in names:
                continue
            names.add(key)
            listed.append({"name": name, "about": about, "repo": repo, "path": path, "commit": commit, "licence": licence, "stars": stars})
    out = ROOT / "src/skillask/library.json"
    out.write_text("[\n" + ",\n".join(json.dumps(s, ensure_ascii=False) for s in listed) + "\n]\n", encoding="utf-8", newline="\n")
    print(len(listed), "skills,", out.stat().st_size // 1000, "KB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
