"""Runs the deciding steps with a local Qwen: python run.py <set> [from-to]. Every second answer is picked. Saves results_<set>_<model>.json.
The address of Ollama is OLLAMA_AT, the model QWEN."""
import json, os, sys, time, urllib.request
from pathlib import Path
from skillask import mind
HERE = Path(__file__).parent
MODEL, AT = os.environ.get("QWEN", "qwen3.5:2b"), os.environ.get("OLLAMA_AT", "http://127.0.0.1:11434")

def ask(call):
    body = {"model": MODEL, "messages": call["messages"], "stream": False, "think": False, "format": call["schema"], "keep_alive": "10m",
            "options": {"temperature": 0, "num_ctx": 6144, "num_predict": call["max_tokens"]}}
    with urllib.request.urlopen(urllib.request.Request(AT + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=300) as r:
        return json.load(r)["message"]["content"]

def talk(q):
    t = time.time(); s = mind.think(mind.begin(q), ask); waits = [round(time.time() - t, 1)]
    while s["ask"]:
        t = time.time(); s = mind.think(mind.answered(s, s["ask"]["options"][len(s["asked"]) % len(s["ask"]["options"])]), ask); waits.append(round(time.time() - t, 1))
    return s, waits

if __name__ == "__main__":
    which = sys.argv[1]; a, _, b = (sys.argv[2] if len(sys.argv) > 2 else "0-99").partition("-")
    out = []
    for q, want, *must in json.loads((HERE / "requests.json").read_text(encoding="utf-8"))[which][int(a):int(b)]:
        s, waits = talk(q); u, skill = s["understood"], s["skill"] or {"how": "none", "id": ""}
        out.append({"request": q, "must": must[0] if must else want, "size": u["size"], "decisions": s["decisions"], "path": s["path"], "found": [f["id"] for f in s["found"]], "choice": s["choice"], "skill": skill, "confidence": s["confidence"], "seconds": waits})
        print(f"\n## {q}  [{u['size']}, hints: {u['hints'] or '-'}, CF {s['confidence']}, {waits}]")
        for d in s["decisions"]: print(f"   {'  ' * d['depth']}{'v' if d['settled'] else 'o'} {d['weight']:g} {d['what']}")
        for x in s["path"]: print(f"   ? {x['question']} -> {x['answer']}  CF {x['confidence']}" if "question" in x else f"   x {x['why']}: {x['refused']}")
        print(f"   {skill['how'].upper()}: {skill['id']}  {s['choice'] and (s['choice']['fit'], s['choice']['id'], s['choice']['need'], s['choice']['why'])}")
        if skill["how"] == "construct" and "-v" in sys.argv: print("      " + skill["text"].replace("\n", "\n      "))
    (HERE / f"results_{which}_{MODEL.replace(':', '-')}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
