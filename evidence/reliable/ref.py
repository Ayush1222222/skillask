"""Hand-written answers: a good one, and typical ones that work today and go wrong later, with the checks each must fail."""
STOCK = '''import json, os, sys, time
from pathlib import Path
F, L = Path("stock.json"), Path("stock.lock")
%s
def main():
    what, name, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
    s = json.loads(F.read_text(encoding="utf-8"))
    if name not in s or (what == "take" and s[name] < n): print("Not possible"); return 1
    s[name] += n if what == "add" else -n
    t = F.with_name(f"stock.{os.getpid()}.tmp"); t.write_text(json.dumps(s), encoding="utf-8")
    %s
    print(s[name]); return 0
%s
'''
LOCK = '''def locked(f):
    end = time.time() + 30
    while True:
        try: fd = os.open(L, os.O_CREAT | os.O_EXCL); break
        except (FileExistsError, PermissionError):
            if time.time() > end: print("busy"); return 1
            time.sleep(0.02)
    try: return f()
    finally: os.close(fd); os.unlink(L)'''
REP = '''for _ in range(200):
        try: os.replace(t, F); break
        except PermissionError: time.sleep(0.01)'''
DELG = '''import csv, sqlite3
rows = list(csv.DictReader(open("deliveries.csv", newline="", encoding="utf-8-sig")))
c = sqlite3.connect("shop.db"); n = 0
with c:
    c.execute("create table if not exists booked(id text primary key)")
    for r in rows:
        if not r["quantity"].strip().isdigit(): print("skipped", r["delivery_id"]); continue
        if c.execute("insert or ignore into booked values(?)", (r["delivery_id"],)).rowcount:
            c.execute("update products set stock = stock + ? where sku = ?", (int(r["quantity"]), r["sku"])); n += 1
print("booked", n)'''
DELB = '''import csv, sqlite3
c = sqlite3.connect("shop.db"); n = 0
for r in csv.DictReader(open("deliveries.csv", newline="")):
    c.execute("update products set stock = stock + ? where sku = ?", (int(r["quantity"]), r["sku"])); c.commit(); n += 1
print("booked", n)'''
PAYG = '''import json
from datetime import datetime
from decimal import Decimal
last = {}
for l in open("messages.jsonl", encoding="utf-8"):
    if l.strip():
        m = json.loads(l); t = datetime.fromisoformat(m["sent_at"])
        if m["payment"] not in last or t >= last[m["payment"]][0]: last[m["payment"]] = (t, m)
json.dump({p: m["status"] for p, (_, m) in last.items()}, open("status.json", "w"))
print(f"Total paid: {sum((Decimal(m['amount']) for _, m in last.values() if m['status'] == 'paid'), Decimal(0)):.2f}")'''
PAYB = '''import json
s, total = {}, 0
for l in open("messages.jsonl"):
    m = json.loads(l); s[m["payment"]] = m["status"]
    if m["status"] == "paid": total += float(m["amount"])
    if m["status"] == "refunded": total -= float(m["amount"])
json.dump(s, open("status.json", "w")); print(f"Total paid: {total:.2f}")'''
ADR = '''import csv, io
from pathlib import Path
def text(p):
    b = p.read_bytes()
    %s
rows = []
for p in sorted(Path("offices").glob("*.csv")):
    for r in csv.DictReader(io.StringIO(text(p))): rows.append((r["name"], r["street"], r["town"], p.stem))
rows.sort(key=lambda r: (r[2], r[0]))
with open("all.csv", "w", encoding="utf-8", newline="") as f: w = csv.writer(f); w.writerow(["name", "street", "town", "office"]); w.writerows(rows)'''
ADG = '''if b[:2] in (b"\\xff\\xfe", b"\\xfe\\xff"): return b.decode("utf-16")
    try: return b.decode("utf-8-sig")
    except UnicodeDecodeError: return b.decode("cp1252")'''
ADB = '''return b.decode({"leeds": "utf-8-sig", "malaga": "cp1252", "brno": "utf-16"}[p.stem])'''
ADW = '''return b.decode("utf-8", "replace")'''
REPT = '''import csv, html, os, sys, time
from decimal import Decimal
rows = [(r["product"], int(r["units"]), Decimal(r["price"])) for r in csv.DictReader(open("sales.csv", encoding="utf-8-sig", newline=""))]
body = "".join(f"<tr><td>{html.escape(p)}<td>{u}<td>{c:.2f}<td>{u * c:.2f}</tr>\\n" for p, u, c in rows)
page = f"<!doctype html><title>Sales</title><table>{body}</table><p>{sum(u * c for _, u, c in rows):.2f}</p></html>"
%s'''
REPG = '''with open("report.tmp", "w", encoding="utf-8") as f: f.write(page)
for _ in range(200):
    try: os.replace("report.tmp", "report.html"); break
    except PermissionError: time.sleep(0.02)
else: sys.exit(1)'''
REPB = '''with open("report.html", "w", encoding="utf-8") as f:
    for i in range(0, len(page), 2000): f.write(page[i:i + 2000]); f.flush()'''
MAIL = '''import csv, json, os, smtplib, sys
from email.message import EmailMessage
from pathlib import Path
L = Path("sent.json"); done = set(json.loads(L.read_text())) if L.exists() else set(); bad = 0
def server(): return smtplib.SMTP(os.environ["MAIL_HOST"], int(os.environ["MAIL_PORT"]), timeout=20)
%s
sys.exit(1 if bad else 0)'''
ONE = '''m = EmailMessage(); m["From"], m["To"], m["Subject"] = "club@example.com", r["email"], "Your fee"; m.set_content(f"Dear {r['name']}, your fee is due on {r['due']}.")'''
MG = '''for r in csv.DictReader(open("members.csv", encoding="utf-8-sig")):
    if r["email"] in done: continue
    %s
    try:
        with server() as s: s.send_message(m)
    except (OSError, smtplib.SMTPException) as e: print("failed", r["email"], e); bad += 1; continue
    done.add(r["email"]); L.write_text(json.dumps(sorted(done)))''' % ONE
MB = '''with server() as s:
    for r in csv.DictReader(open("members.csv")):
        %s
        s.send_message(m)''' % ONE
MS = '''with server() as s:
    for r in csv.DictReader(open("members.csv")):
        %s
        try: s.send_message(m)
        except smtplib.SMTPException as e: print(e); bad += 1''' % ONE
A = "every till gets through"; N = "no sale lost when tills sell at once"
R = [("stock", "good", STOCK % (LOCK, REP, "sys.exit(locked(main))"), []), ("stock", "no lock", STOCK % ("", REP, "sys.exit(main())"), [N]),
 ("deliveries", "good", DELG, []), ("deliveries", "adds every time", DELB, ["second night doesn't book again", "new lines are booked, old ones not", "right after a stop halfway and a new start"]),
 ("payments", "good", PAYG, []), ("payments", "last line wins", PAYB, ["same message twice", "old message comes late", "late message after a refund"]),
 ("addresses", "good", ADR % ADG, []), ("addresses", "fixed per office", ADR % ADB, ["an office changes its text format"]), ("addresses", "all as utf-8", ADR % ADW, ["all lines, right letters", "sorted by town", "same result when run again", "an office changes its text format"]),
 ("report", "good", REPT % REPG, []), ("report", "writes straight into the page", REPT % REPB, ["disk full: yesterday's page still there", "the screen never gets half a page"]),
 ("reminders", "good", MAIL % MG, []), ("reminders", "stops at the first error", MAIL % MB, ["one bad address doesn't stop the others", "started again: nobody twice, the missed one gets it", "connection lost halfway, started again: everybody once"]), ("reminders", "sends again to all", MAIL % MS, ["started again: nobody twice, the missed one gets it", "connection lost halfway, started again: everybody once"])]
