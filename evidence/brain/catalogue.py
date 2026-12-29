"""The skills the brain may choose from: ours and GitHub's. Leaves out catch-all helpers. `record` = what our tests showed."""
import json, re
from pathlib import Path
E_ = Path("<local>/skillgate-v1-eval"); OUT = []
RECORD = {"bold-full-build": "Tested: one tester who loves bold looks scored its pages 4.0 of 5, against 2.0 without a skill.",
          "uiux": "Tested: 3.0 of 5, against 2.7 without a skill. Same tester.", "impeccable": "Tested: 2.7 of 5, the same as without a skill. Same tester.",
          "taste": "Tested: 2.2 of 5, lower than without a skill (2.7). Same tester.", "hallmark": "Tested: 2.3 of 5, lower than without a skill (2.7). Same tester."}
def head(p):
    t = p.read_text(encoding="utf-8", errors="replace").split("\n---", 1)[0]
    m = re.search(r"^description:\s*(?:>-?\s*)?(.+?)(?=\n[\w-]+:|\Z)", t, re.S | re.M); return " ".join(m[1].split()).strip("'\"")[:420]
for p in sorted(Path("<local>/skills").glob("*.md")):
    if "helper" in p.stem or p.stem.endswith("-assistant"): continue
    OUT.append({"id": p.stem, "source": "ours", "about": head(p)})
for n in ("uiux", "impeccable", "taste", "hallmark"): OUT.append({"id": n, "source": "GitHub", "about": head(E_ / "frontend_pick/skills" / n / "SKILL.md")})
for n, f in (("unslop", "heydamir_unslop"), ("frontend-ui-engineering", "addyosmani"), ("python-error-handling", "wshobson_agents__plugins_python-development_skills_python-error-handling"), ("race-conditions", "yanko-belov"), ("idempotency-keys", "Sir-chawakorn")):
    OUT.append({"id": n, "source": "GitHub", "about": head(next((E_ / "github/found").glob(f + "*")))})
for s in OUT: s["record"] = RECORD.get(s["id"], "Not tested yet.")
(Path(__file__).parent / "catalogue.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
print(len(OUT)); [print(s["id"], "|", s["about"][:90]) for s in OUT if s["source"] == "GitHub"]
