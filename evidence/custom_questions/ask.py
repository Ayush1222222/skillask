"""Four sessions of Claude Sonnet with the real MCP server, then the simulated person. Writes talks.json"""
import json, random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from skillask import brain as B
from job import FACTS, REQUEST, TOOLS
SYSTEM = """A person asked for a program. They know the facts listed below, and are now asked some questions about it.
For each question, give the ids of the facts that the question directly asks for: someone who knows the fact would naturally say it as the answer.
Don't stretch. If a question only touches the subject of a fact, or no fact answers it, give an empty list. Judge every question on its own."""
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answers"], "properties": {"answers": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["number", "facts"], "properties": {"number": {"type": "integer"}, "facts": {"type": "array", "items": {"type": "string", "enum": list(FACTS)}}}}}}}

def session(n):
    d = Path(tempfile.mkdtemp(prefix="ask-")); (d / "tools.csv").write_text(TOOLS, encoding="utf-8")
    (d / "m.json").write_text(json.dumps({"mcpServers": {"skillask": {"command": sys.executable, "args": ["-m", "skillask.cli", "mcp"]}}}))
    for _ in range(3):
        r = subprocess.run([B._claude(), "-p", "--model", "claude-sonnet-5-6", "--setting-sources", "", "--strict-mcp-config", "--mcp-config", str(d / "m.json"), "--allowedTools", "mcp__skillask__*",
            "--disallowedTools", "Write,Edit,Bash,PowerShell,Agent", "--no-session-persistence", "--output-format", "stream-json", "--verbose", "--max-turns", "8"],
            input=REQUEST, capture_output=True, text=True, encoding="utf-8", cwd=d, env=B.plan_env(), timeout=170)
        for line in r.stdout.splitlines():
            try: e = json.loads(line)
            except ValueError: continue
            c = (e.get("message") or {}).get("content") if e.get("type") == "user" else None
            for b in c if isinstance(c, list) else []:
                t = b.get("content"); t = "".join(x.get("text", "") for x in t if isinstance(x, dict)) if isinstance(t, list) else str(t)
                if '"ask_the_person"' in t: return json.loads(t)["questions"]
    raise SystemExit(f"session {n} asked nothing")

def talk(n):
    q = [x for x in session(n) if x["id"] != "skill_source"]; order = q[:]; random.Random(n).shuffle(order)
    text = "Request:\n" + REQUEST + "\n\nFacts:\n" + "\n".join(f"{k}: {v}" for k, v in FACTS.items()) + "\n\nQuestions:\n" + "\n".join(f"{i}. {x['question']} Options: {' / '.join(x['options'])}" for i, x in enumerate(order, 1))
    got = {a["number"]: a["facts"] for a in B.ask_model(SYSTEM, text, SCHEMA)[0]["answers"]}
    for i, x in enumerate(order, 1): x["facts"] = got.get(i, []); x["answer"] = " ".join(FACTS[f] for f in x["facts"]) or B.YOU_DECIDE
    own = [x for x in q if not x["id"].startswith("more_")]
    return {"n": n, "questions": q, "fixed": B.for_claude(REQUEST, own), "custom": B.for_claude(REQUEST, q)}
if __name__ == "__main__":
    with ThreadPoolExecutor(4) as p: r = list(p.map(talk, (1, 2, 3, 4)))
    Path("talks.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    for t in r:
        for q in t["questions"]: print(t["n"], q["id"], "|", q["question"], "->", q["facts"])
