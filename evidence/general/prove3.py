"""References pass everything; each planted fault is caught by its own check."""
import sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import checks
REF = {"data": '''import csv, re, sys
from collections import Counter
from datetime import datetime
from decimal import Decimal
sys.stdout.reconfigure(encoding="utf-8")
def day(s):
    for f in ("%Y-%m-%d", "%d/%m/%Y"):
        try: return datetime.strptime(s, f).strftime("%Y-%m-%d")
        except ValueError: pass
    raise ValueError("date")
import io
try: b = open(sys.argv[1], "rb").read()
except OSError: sys.exit("Can't open " + sys.argv[1])
try: t = b.decode("utf-8-sig")
except UnicodeDecodeError: t = b.decode("cp1252")
with io.StringIO(t, newline="") as f: r = csv.DictReader(f); cols = r.fieldnames; raw = list(r)
seen, out, bad, items, who, names = set(), [], [], Counter(), Counter(), {}
people = {}
for x in raw:
    x = {k: (v or "").strip() for k, v in x.items() if k}
    if not any(x.values()): continue
    if x["order_id"] in seen: continue
    try: x["date"] = day(x["date"]); q = int(x["qty"]); p = Decimal(re.sub("[£,]", "", x["price"])); x["price"] = f"{p:.2f}"
    except (ValueError, ArithmeticError): bad.append(x["order_id"]); continue
    seen.add(x["order_id"]); out.append(x); n = names.setdefault(x["item"].lower(), x["item"]); items[n] += q * p; w = people.setdefault(x["customer"].lower(), x["customer"]); who[w] += q * p
try:
    with open(sys.argv[2], "w", encoding="utf-8", newline="") as f: w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(out)
except OSError: sys.exit("Can't write " + sys.argv[2])
print("Orders", len(out)); print(f"Total £{sum(items.values()):,.2f}")
for n, v in items.most_common(): print(n, f"£{v:,.2f}")
for n, v in who.most_common(3): print(n, f"£{v:,.2f}")
if bad: print("Left out:", ", ".join(bad))
''', "cli": '''import json, os, sys, time
from decimal import Decimal, InvalidOperation
sys.stdout.reconfigure(encoding="utf-8")
F = os.environ.get("SPEND_FILE") or "spend.json"
def load():
    if not os.path.exists(F): return []
    if not os.path.getsize(F): return []
    try: return json.load(open(F, encoding="utf-8"))
    except ValueError: sys.exit("The data file is damaged: " + F)
def save(d): json.dump(d, open(F + ".tmp", "w", encoding="utf-8")); os.replace(F + ".tmp", F)
a = sys.argv[1:]
if not a: sys.exit("Use: add AMOUNT CATEGORY [NOTE] | list | remove N | total")
os.makedirs(os.path.dirname(F) or ".", exist_ok=True)
for _ in range(300):
    try: os.close(os.open(F + ".lock", os.O_CREAT | os.O_EXCL)); break
    except OSError: time.sleep(.03)
import atexit; atexit.register(lambda: os.path.exists(F + ".lock") and os.remove(F + ".lock"))
d = load()
if a[0] == "add":
    try: m = Decimal(a[1])
    except InvalidOperation: sys.exit("Not an amount")
    if not m.is_finite(): sys.exit("Not an amount")
    d.append({"id": max([e["id"] for e in d], default=0) + 1, "m": str(m), "c": a[2], "n": " ".join(a[3:])}); save(d); print("Saved")
elif a[0] == "list":
    for e in d: print(e["id"], f"{Decimal(e['m']):.2f}", e["c"], e["n"])
elif a[0] == "remove":
    k = [e for e in d if str(e["id"]) != a[1]]
    if len(k) == len(d): sys.exit("No entry " + a[1])
    save(k)
elif a[0] == "total":
    t = {}
    for e in d: k = e["c"].lower(); t[k] = t.get(k, 0) + Decimal(e["m"])
    print(f"Total {sum(t.values()):.2f}")
    for c, v in t.items(): print(c, f"{v:.2f}")
''', "readme": '''# tally
Counts words. Needs Python 3.11 or newer.
```
python tally.py sample.txt
python tally.py *.txt --top 5 --json
python tally.py sample.txt --ignore skip.txt --save out.txt
```
| Option | Does | Default |
|---|---|---|
| `--top N` | words to show | 10 |
| `--min-length N` | skip shorter words | 3 |
| `--ignore FILE` | words to leave out | none |
| `--json` | JSON | off |
| `--save FILE` | write to a file. It overwrites an existing file. | screen |

Put `top` and `min_length` in tally.toml in the current folder to change the defaults. An option on the command line overrides it.
Only letters count: numbers are ignored.
It ends with code 1 if it can not read a file.
If there are no words to count it prints nothing and ends with code 3.
'''}
N = {"data": "clean.py", "cli": "spend.py", "readme": "README.md"}
BUGS = [("data","d_runs","w.writeheader(); ",""),("data","d_dates",'("%Y-%m-%d", "%d/%m/%Y")','("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y")'),("data","d_price",'f"{p:.2f}"','str(p.normalize())'),("data","d_total","sum(items.values())","sum(Decimal(o['price']) for o in out)"),("data","d_items","items[n] += q * p","items[n] = q * p"),("data","d_best","who.most_common(3)","who.most_common(2)"),
 ("data","d_twice",'if x["order_id"] in seen: continue',"pass"),("data","d_zeros",'out.append(x);','x["order_id"] = str(int(x["order_id"])); out.append(x);'),("data","d_same_item",'x["item"].lower()','x["item"]'),("data","d_thousand",'"[£,]"','"[£]"'),("data","d_bad_row",'if bad: print("Left out:", ", ".join(bad))',""),("data","d_blank","if not any(x.values()): continue","if not any(x.values()): x['order_id'] = 'zz'; x['date'] = '2026-01-01'; x['qty'] = '0'; x['price'] = '0'"),("data","d_none","seen, out,","raw[0]; seen, out,"),("data","d_missing","except OSError: sys.exit(\"Can't open \" + sys.argv[1])","except KeyError: pass"),("data","d_excel",'b.decode("utf-8-sig")','b.decode("utf-8")'),
 ("cli","c_add",'os.environ.get("SPEND_FILE") or ',""),("cli","c_no_note",'" ".join(a[3:])',"a[3]"),("cli","c_total",'t.get(k, 0)',"0"),("cli","c_remove","save(k)","save(d[1:])"),("cli","c_default",'"spend.json"','"data.json"'),("cli","c_pennies",'+ Decimal(e["m"])','+ round(Decimal(e["m"]), 0)'),("cli","c_not_money","if not m.is_finite(): sys.exit(\"Not an amount\")",""),("cli","c_unknown","if len(k) == len(d): sys.exit(\"No entry \" + a[1])",""),("cli","c_numbers",'max([e["id"] for e in d], default=0) + 1',"len(d) + 1"),("cli","c_first","if not os.path.exists(F): return []",""),("cli","c_lost","if not a: sys.exit(\"Use: add AMOUNT CATEGORY [NOTE] | list | remove N | total\")",""),("cli","c_damaged",'sys.exit("The data file is damaged: " + F)',"return []"),("cli","c_symbols",'sys.stdout.reconfigure(encoding="utf-8")',""),
 ("readme","r_options","--min-length","--minimum"),("readme","r_try","python tally.py sample.txt\n","python tally.py a.txt\n"),("readme","r_commands","--top 5 --json","--top five --json"),("readme","r_settings","tally.toml","a file"),("readme","r_old_flag","Counts words.","Counts words. Use --limit 5 for fewer."),("readme","r_defaults","| words to show | 10 |","| words to show | 20 |"),("readme","r_python","3.11 or newer","3"),("readme","r_invented","Counts words.","Counts words. Run pip install tally first."),("readme","r_overwrite"," It overwrites an existing file.",""),("readme","r_silence","If there are no words to count it prints nothing and ends with code 3.\n",""),
 ("data","x_excel_save",'t = b.decode("cp1252")',"raise"),("data","x_foreign",'sys.stdout.reconfigure(encoding="utf-8")\n',""),("data","x_locked",'except OSError: sys.exit("Can\'t write " + sys.argv[2])',"except OSError: pass"),("data","x_same_person",'people.setdefault(x["customer"].lower()','people.setdefault(x["customer"]'),("data","x_not_a_date",'raise ValueError("date")','return "2026-02-28"'),
 ("cli","x_dash_note",'" ".join(a[3:])','" ".join(z for z in a[3:] if z[0] != "-")'),("cli","x_case",'e["c"].lower()','e["c"]'),("cli","x_empty_file",'    if not os.path.getsize(F): return []\n    try: return json.load(open(F, encoding="utf-8"))\n    except ValueError: sys.exit("The data file is damaged: " + F)','    return json.load(open(F, encoding="utf-8"))'),("cli","x_folder",'os.makedirs(os.path.dirname(F) or ".", exist_ok=True)',"os.path.dirname(F) and not os.path.exists(os.path.dirname(F)) and sys.exit(0)"),("cli","x_words",'" ".join(a[3:])','"".join(a[3:4])'),("cli","x_two","except OSError: time.sleep(.03)","except OSError: break"),
 ("readme","x_wins"," An option on the command line overrides it.",""),("readme","x_where"," in the current folder",""),("readme","x_pieces","Only letters count: numbers are ignored.\n",""),("readme","x_code","It ends with code 1 if it can not read a file.\n","")]
def one(j):
    task, name, text = j
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / N[task]).write_text(text, encoding="utf-8")
        got = {"x": {name: checks.once(d, task, getattr(checks, name))}} if name else checks.grade(d, task)
    return task, name, {k: v for g in got.values() for k, v in g.items() if v}
if __name__ == "__main__":
    jobs = [(t, None, REF[t]) for t in REF]
    for t, n, a, b in BUGS: assert REF[t].count(a) >= 1, (t, n, a); jobs.append((t, n, REF[t].replace(a, b, 1) if n != "r_try" else REF[t].replace("sample.txt", "a.txt")))
    miss = {c.__name__ for k in checks.CHECKS.values() for cs in k.values() for c in cs} - {b[1] for b in BUGS}; assert not miss, miss
    bad = 0
    with ThreadPoolExecutor(6) as pool:
        for t, n, f in pool.map(one, jobs):
            ok = bool(f) if n else not f; bad += not ok
            if not n or not ok: print("ok " if ok else "BAD", t, n or "reference", f)
    print(len(BUGS), "planted faults,", bad, "wrong"); sys.exit(bool(bad))
