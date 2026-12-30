import csv, json, sys
from datetime import date
try: rows = json.load(open("loans.json"))
except Exception: rows = []
a = sys.argv[1:]
if a[0] == "who": print("\n".join(r[1] for r in rows if r[0] == a[1]))
elif a[0] == "overdue": print("\n".join(f"{r[0]} {r[1]}" for r in rows if (date.fromisoformat(a[1]) - date.fromisoformat(r[2])).days > 14))
else:
    if a[0] == "lend":
        n = {r["tool"]: int(r["count"]) for r in csv.DictReader(open("tools.csv"))}
        if sum(r[0] == a[1] for r in rows) >= n.get(a[1], 0): print("none left"); sys.exit(1)
        rows.append(a[1:])
    else:
        hit = [r for r in rows if r[:2] == a[1:3]]
        if not hit: print("not lent"); sys.exit(1)
        rows.remove(hit[0])
    json.dump(rows, open("loans.json", "w"))
