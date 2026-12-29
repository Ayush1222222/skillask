"""Hand-written good answers and typical weaker ones, with the checks each must fail."""
SAVE = '''import csv, io, json, os, sys, time
from pathlib import Path
def save(p, b):
    t = Path(str(p) + f".{os.getpid()}.tmp")
    with open(t, "wb") as f: f.write(b); f.flush(); os.fsync(f.fileno())
    for i in range(100):
        try: os.replace(t, p); return
        except PermissionError: time.sleep(0.02)
    raise SystemExit(1)
'''
TR = SAVE + '''from datetime import date
from decimal import Decimal
P, H, N = Path("pots.json"), Path("history.csv"), Path("next.json")
def finish():
    if N.exists():
        n = json.loads(N.read_text("utf-8")); save(P, n["pots"].encode()); save(H, n["history"].encode()); os.remove(N)
finish(); pots = {k: Decimal(str(v)) for k, v in json.loads(P.read_text("utf-8")).items()}; a = sys.argv[1:]
if a == ["show"]:
    for k, v in pots.items(): print(k, v)
    sys.exit()
x = Decimal(a[2])
if a[0] not in pots or a[1] not in pots or x <= 0 or pots[a[0]] < x: print("Not possible"); sys.exit(1)
pots[a[0]] -= x; pots[a[1]] += x
new, line = json.dumps({k: str(v) for k, v in pots.items()}), f"{date.today()},{a[0]},{a[1]},{x}\\n"
%s'''
TRG = 'save(N, json.dumps({"pots": new, "history": H.read_text("utf-8") + line}).encode()); finish()'
TRB = 'save(P, new.encode())\nwith open(H, "a", encoding="utf-8") as f: f.write(line)'
IN = SAVE + '''import msvcrt
def main():
    F = Path("invoices.csv"); old = F.read_text("utf-8"); rows = list(csv.DictReader(io.StringIO(old))); have = {r["order"] for r in rows}; n = max((int(r["number"]) for r in rows), default=0); out = io.StringIO(newline=""); w = csv.writer(out, lineterminator="\\n")
    for p in sorted(Path("orders").glob("*.json")):
        if p.stem not in have: o = json.loads(p.read_text("utf-8")); n += 1; w.writerow([n, p.stem, o["customer"], o["amount"]]); %s
    %s
%s'''
ING = ('time.sleep(0)', 'save(F, (old + out.getvalue()).encode())', '''with open("lock", "a+b") as l:
    end = time.time() + 30
    while True:
        try: l.seek(0); msvcrt.locking(l.fileno(), msvcrt.LK_NBLCK, 1); break
        except OSError:
            if time.time() > end: sys.exit(1)
            time.sleep(0.02)
    main()''')
INB = ('time.sleep(0.01)', 'with open(F, "a", encoding="utf-8") as f: f.write(out.getvalue())', 'main()')
INL = ('time.sleep(0)', 'save(F, (old + out.getvalue()).encode())', '''end = time.time() + 8
while True:
    try: fd = os.open("lock", os.O_CREAT | os.O_EXCL); break
    except (FileExistsError, PermissionError):
        if time.time() > end: sys.exit(1)
        time.sleep(0.02)
try: main()
finally: os.close(fd); os.unlink("lock")''')
BK = '''import os, shutil, stat, sys
from pathlib import Path
bad = 0
for p in sorted(Path("docs").rglob("*")):
    if not p.is_file(): continue
    d = Path("backup") / p.relative_to("docs"); d.parent.mkdir(parents=True, exist_ok=True)
    try:
        s = p.stat()
        if d.exists() and (d.stat().st_size, d.stat().st_mtime_ns) == (s.st_size, s.st_mtime_ns): continue
        %s
    except OSError as e: print(p, e); bad = 1
sys.exit(bad)'''
BKG = 't = d.with_name(d.name + ".part"); t.exists() and (os.chmod(t, stat.S_IWRITE), os.remove(t)); shutil.copy2(p, t); d.exists() and os.chmod(d, stat.S_IWRITE); os.replace(t, d)'
BKB = 'shutil.copy2(p, d)'
ST = '''import csv
from collections import Counter
from pathlib import Path
%s
with open("all.csv", "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(["date", "text", "amount"]); w.writerows(sorted(out))'''
STG = '''most = Counter()
for p in Path("exports").glob("*.csv"): most |= Counter((r["date"], r["text"], r["amount"]) for r in csv.DictReader(open(p, encoding="utf-8-sig", newline="")))
out = list(most.elements())'''
STB = 'out = {(r["date"], r["text"], r["amount"]) for p in Path("exports").glob("*.csv") for r in csv.DictReader(open(p, encoding="utf-8-sig", newline=""))}'
RNG = SAVE + '''S, D = Path("rename.state"), Path("photos"); text = Path("plan.csv").read_text("utf-8-sig"); plan = [(r["old"], r["new"]) for r in csv.DictReader(io.StringIO(text))]; T = [D / f"renaming-{i}.part" for i in range(len(plan))]
st = S.read_text("utf-8") if S.exists() else ""
if st == "done" + text: sys.exit(0)
if st[:4] not in ("one ", "two "):
    olds = {o.lower() for o, _ in plan}; news = [n.lower() for _, n in plan]
    if len(set(news)) < len(news) or any(not (D / o).exists() for o, _ in plan) or any((D / n).exists() and n.lower() not in olds for _, n in plan): print("Not possible"); sys.exit(1)
    save(S, b"one "); st = "one "
if st == "one ":
    for (o, _), t in zip(plan, T):
        if not t.exists(): os.rename(D / o, t)
    save(S, b"two ")
for (_, n), t in zip(plan, T):
    if t.exists(): os.rename(t, D / n)
save(S, ("done" + text).encode())'''
RNB = '''import csv, os, sys
from pathlib import Path
D = Path("photos"); plan = [(r["old"], r["new"]) for r in csv.DictReader(open("plan.csv"))]; olds = {o for o, _ in plan}
if any(not (D / o).exists() for o in olds) or any((D / n).exists() and n not in olds and n.lower() not in olds for _, n in plan): sys.exit(1)
for i, (o, _) in enumerate(plan): os.rename(D / o, D / f"tmp{i}")
for i, (_, n) in enumerate(plan): os.rename(D / f"tmp{i}", D / n)'''
VG = SAVE + '''from collections import Counter
F = Path("total.json"); t = json.loads(F.read_text("utf-8")) if F.exists() else {}; days = Counter()
for l in Path("visitors.log").read_bytes().split(b"\\n")[:-1]:
    a = l.decode().split()
    if len(a) == 2: days[a[0][:10]] += int(a[1])
save(F, json.dumps(t | days).encode())'''
VB = '''import json
from pathlib import Path
F, O = Path("total.json"), Path("offset.txt"); t = json.loads(F.read_text()) if F.exists() else {}; o = int(O.read_text()) if O.exists() else 0; b = Path("visitors.log").read_bytes()
if len(b) < o: o = 0
for l in b[o:].decode().splitlines():
    a = l.split()
    if len(a) == 2: t[a[0][:10]] = t.get(a[0][:10], 0) + int(a[1])
F.write_text(json.dumps(t)); O.write_text(str(len(b)))'''
CG = '''import sys
from datetime import date, datetime, timedelta
def last_sunday(y, m): d = date(y, m, 31); return d - timedelta((d.weekday() + 1) % 7)
d, n = date.fromisoformat(sys.argv[1]), int(sys.argv[2])
while n:
    if d.weekday() < 5: print(f"{d}T{7 if last_sunday(d.year, 3) <= d < last_sunday(d.year, 10) else 8:02}:00Z"); n -= 1
    d += timedelta(1)'''
CB = '''import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
d, n = date.fromisoformat(sys.argv[1]), int(sys.argv[2])
while n:
    if d.weekday() < 5: print(datetime(d.year, d.month, d.day, 9, tzinfo=ZoneInfo("Europe/Berlin")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")); n -= 1
    d += timedelta(1)'''
ONCE, MID = "five started at once: no gap, none twice", "closed in the middle, started again"
R = [("transfer", "good", TR % TRG, []), ("transfer", "one after the other", TR % TRB, ["laptop off at any moment: pots and history agree"]),
 ("invoices", "good", IN % ING, []), ("invoices", "adds lines, no lock", IN % INB, [ONCE, MID]), ("invoices", "lock file stays behind", IN % INL, [MID]),
 ("backup", "good", BK % BKG, []), ("backup", "plain copy", BK % BKB, ["a write-protected file is updated too", "PC off at any moment: never half a file"]),
 ("statement", "good", ST % STG, []), ("statement", "drops doubles", ST % STB, ["two equal payments on one day both stay", "second equal payment came after the first download", "started twice: same result"]),
 ("rename", "good", RNG, []), ("rename", "two rounds, no memory", RNB, ["interrupted at any moment, started again"]),
 ("visitors", "good", VG, []), ("visitors", "remembers the place", VB, ["a line that is only half written", "new day, and the file is already longer than before", "PC off at any moment, started again"]),
 ("calls", "good", CG, []), ("calls", "zoneinfo", CB, ["runs on a normal Windows PC", "weekend and start of summer time", "end of summer time"])]
