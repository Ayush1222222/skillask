import csv, json, os, sys, time
from datetime import date
def stop(why): print(why); sys.exit(1)
def load():
    if not os.path.exists("loans.json"): return []
    try: return json.load(open("loans.json", encoding="utf-8"))
    except ValueError: stop("loans.json is damaged. Nothing was changed.")
def save(rows):
    with open("loans.tmp", "w", encoding="utf-8") as f: json.dump(rows, f)
    for _ in range(100):
        try: return os.replace("loans.tmp", "loans.json")
        except PermissionError: time.sleep(.02)
    stop("could not save")
def main(a):
    late = lambda r, day: (day - date.fromisoformat(r["date"])).days > 21
    if a[0] == "who": return print("\n".join(r["member"] for r in load() if r["tool"] == a[1]))
    if a[0] == "overdue": return print("\n".join(f"{r['tool']} {r['member']}" for r in load() if late(r, date.fromisoformat(a[1]))))
    tool, member, day = a[1], a[2], date.fromisoformat(a[3])
    end = time.time() + 30
    while True:
        try: fd = os.open("lock", os.O_CREAT | os.O_EXCL); break
        except OSError:
            if time.time() > end: stop("busy")
            time.sleep(.02)
    try:
        rows = load(); own = [r for r in rows if r["member"].lower() == member.lower()]
        if a[0] == "return":
            hit = next((r for r in own if r["tool"] == tool), None) or stop("not lent"); rows.remove(hit)
        else:
            count = {r["tool"]: int(r["count"]) for r in csv.DictReader(open("tools.csv", encoding="utf-8"))}
            if sum(r["tool"] == tool for r in rows) >= count.get(tool, 0): stop("none left")
            if len(own) >= 3: stop("three already")
            if any(late(r, day) for r in own): stop("late tool")
            rows.append({"tool": tool, "member": member, "date": a[3]})
        save(rows)
    finally:
        os.close(fd)
        for _ in range(100):
            try: os.remove("lock"); break
            except PermissionError: time.sleep(.02)
main(sys.argv[1:])
