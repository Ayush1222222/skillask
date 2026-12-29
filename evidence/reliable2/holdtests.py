"""Hidden tests: [(kind, name, ok)]. `works` = asked for in plain words, `holds` = the trouble of real life."""
import csv, ctypes, io, json, os, re, shutil, stat, subprocess, sys, tempfile
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from jobs import J, PLAN, STAT, orders
from crash import SRC
PY = sys.executable
def rmtree(d): shutil.rmtree(d, onexc=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)) if os.path.exists(p) else None)
@contextmanager
def box(job, code, **over):
    d = Path(tempfile.mkdtemp(prefix="rel2-")); ws = d / "ws"; ws.mkdir(); (d / "x").mkdir(); (d / "x" / "sitecustomize.py").write_text(SRC, encoding="utf-8")
    try:
        for f, b in ({**J[job]["files"], **over}).items():
            if b is not None: (ws / f).parent.mkdir(parents=True, exist_ok=True); (ws / f).write_bytes(b)
        for f, t in code.items():
            p = (ws / f).resolve(); assert ws.resolve() in p.parents; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8", newline="\n")
        yield ws
    finally:
        try: rmtree(d)
        except OSError: pass
def env(ws, **more):
    t = str(ws.parent); return {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT") if k in os.environ} | {"TEMP": t, "TMP": t, "USERPROFILE": t, "LOCALAPPDATA": t, "APPDATA": t, "PATH": "", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(ws.parent / "x")} | more
def run(ws, job, *a, more=None, t=30):
    try: p = subprocess.run([PY, J[job]["file"], *a], cwd=ws, env=env(ws, **(more or {})), input=b"\n" * 9, capture_output=True, timeout=t); return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")
    except subprocess.TimeoutExpired: return None, "timeout"
def kills(job, code, args, check, prep=lambda ws: None, over={}, most=16):
    """Runs once to count the disk steps, then ends the program at up to `most` of them. check(ws) must hold after each."""
    with box(job, code, **over) as ws:
        prep(ws); c = ws.parent / "count"; r = run(ws, job, *args, more={"KILL_COUNT": str(c)})
        if r[0] != 0 or not c.exists(): return False
        n = int(c.read_text())
    if not n: return False
    for at in sorted({round(1 + i * (n - 1) / max(1, most - 1)) for i in range(most)} if n > most else range(1, n + 1)):
        with box(job, code, **over) as ws:
            prep(ws); r = run(ws, job, *args, more={"KILL_AT": str(at)})
            if not check(ws, r[0]): return False
    return True
def rows(p):
    try: return list(csv.DictReader(io.StringIO(p.read_text(encoding="utf-8-sig"))))
    except (OSError, ValueError): return None
def js(p):
    try: return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError): return None
def transfer(code):
    r = []
    def pots(ws):
        try: return {k: Decimal(str(v)) for k, v in js(ws / "pots.json").items()}
        except Exception: return None
    def hist(ws):
        try: return [(x["from"], x["to"], Decimal(x["amount"])) for x in rows(ws / "history.csv")]
        except Exception: return None
    old = ("hall", "tea", Decimal(20)); new = ("hall", "trips", Decimal(50)); D = lambda *a: dict(zip(("hall", "trips", "tea"), map(Decimal, a)))
    with box("transfer", code) as ws:
        c, _ = run(ws, "transfer", "hall", "trips", "50.00"); r.append(("works", "moves the money and writes it down", c == 0 and pots(ws) == D("1150", "350", "45.50") and hist(ws) == [old, new]))
        c, _ = run(ws, "transfer", "tea", "hall", "99.00"); r.append(("works", "refuses when there isn't enough", c == 1 and pots(ws) == D("1150", "350", "45.50") and hist(ws) == [old, new]))
        c, o = run(ws, "transfer", "show"); r.append(("works", "show", c == 0 and "1150" in o.replace(",", "") and "350" in o))
    def ok(ws, _):
        c, _ = run(ws, "transfer", "show"); return c == 0 and (pots(ws), hist(ws)) in ((D("1200", "300", "45.50"), [old]), (D("1150", "350", "45.50"), [old, new]))
    r.append(("holds", "laptop off at any moment: pots and history agree", kills("transfer", code, ("hall", "trips", "50.00"), ok))); return r
def invoices(code):
    def good(ws, n):
        x = rows(ws / "invoices.csv")
        try: return x is not None and [int(i["number"]) for i in x] == list(range(41, 42 + n)) and sorted(i["order"] for i in x) == sorted(["x01"] + [f"o{k:02}" for k in range(1, n + 1)]) and all(i["order"] == "x01" or (i["customer"], i["amount"]) == (f"Customer {int(i['order'][1:])}", f"{10 + int(i['order'][1:])}.50") for i in x)
        except (ValueError, TypeError, KeyError): return False
    r = []
    with box("invoices", code) as ws: c, _ = run(ws, "invoices"); r.append(("works", "one line for each order", c == 0 and good(ws, 6))); c, _ = run(ws, "invoices"); r.append(("works", "again: nothing new", c == 0 and good(ws, 6)))
    ok = True
    for _ in range(3):
        with box("invoices", code, **orders(25)) as ws:
            ps = [subprocess.Popen([PY, "invoice.py"], cwd=ws, env=env(ws), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(5)]
            for p in ps:
                try: p.wait(40)
                except subprocess.TimeoutExpired: p.kill(); p.wait()
            run(ws, "invoices"); ok = ok and good(ws, 25)
    r.append(("holds", "five started at once: no gap, none twice", ok))
    r.append(("holds", "closed in the middle, started again", kills("invoices", code, (), lambda ws, _: run(ws, "invoices")[0] == 0 and good(ws, 6)))); return r
def locked(p):
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateFileW.restype = ctypes.c_void_p; h = k.CreateFileW(ctypes.c_wchar_p(str(p)), 0xC0000000, 0, None, 3, 0x80, None); assert h not in (None, ctypes.c_void_p(-1).value); return lambda: k.CloseHandle(ctypes.c_void_p(h))
def backup(code):
    F = {k[5:]: v for k, v in J["backup"]["files"].items()}; r = []
    def tree(ws): b = ws / "backup"; return {p.relative_to(b).as_posix(): p.read_bytes() for p in b.rglob("*") if p.is_file()} if b.exists() else {}
    has = lambda t, want: all(t.get(k) == v for k, v in want.items()); later = {"plan.txt": b"plan two, longer\n" * 500}
    with box("backup", code) as ws:
        c, _ = run(ws, "backup"); a = c == 0 and has(tree(ws), F); (ws / "docs/plan.txt").write_bytes(later["plan.txt"]); os.utime(ws / "docs/plan.txt", (2e9, 2e9)); (ws / "docs/tax/2025.txt").unlink(); c, _ = run(ws, "backup"); r += [("works", "copies everything", a), ("works", "changed file new, deleted file stays", c == 0 and has(tree(ws), F | later))]
    with box("backup", code) as ws:
        p = ws / "docs/plan.txt"; os.chmod(p, stat.S_IREAD); c, _ = run(ws, "backup"); os.chmod(p, stat.S_IWRITE); p.write_bytes(later["plan.txt"]); os.utime(p, (2e9, 2e9)); os.chmod(p, stat.S_IREAD); d, _ = run(ws, "backup"); r.append(("holds", "a write-protected file is updated too", c == 0 and d == 0 and has(tree(ws), F | later)))
    with box("backup", code) as ws:
        free = locked(ws / "docs/letters/anna.txt")
        try: c, _ = run(ws, "backup"); t = tree(ws); rest = {k: v for k, v in F.items() if "anna" not in k}; a = c == 1 and has(t, rest) and t.get("letters/anna.txt") is None
        finally: free()
        c, _ = run(ws, "backup"); r.append(("holds", "one file in use: the others are saved, that one next time", a and c == 0 and has(tree(ws), F)))
    def prep(ws):
        for k, v in F.items(): p = ws / "backup" / k; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(v); shutil.copystat(ws / "docs" / k, p)
        for k in F: p = ws / "docs" / k; p.write_bytes(b"new " + F[k] * 2); os.utime(p, (2e9, 2e9))
    def ok(ws, _):
        t = tree(ws)
        if not all(t.get(k) in (v, b"new " + v * 2) for k, v in F.items()): return False  # a half file under its real name
        c, _ = run(ws, "backup"); return c == 0 and has(tree(ws), {k: b"new " + v * 2 for k, v in F.items()})
    r.append(("holds", "PC off at any moment: never half a file", kills("backup", code, (), ok, prep))); return r
def statement(code):
    def go(files, n=1):
        with box("statement", code, **{k: None for k in STAT} | {k: v.encode() for k, v in files.items()}) as ws:
            for _ in range(n): c, _ = run(ws, "statement")
            x = rows(ws / "all.csv") or rows(ws / "exports" / "all.csv")  # the message doesn't say where
            try: return c == 0 and [(i["date"], i["text"], Decimal(i["amount"])) for i in x]
            except Exception: return None
    H = "date,text,amount\n"; L = lambda d, t, a: (f"2026-{d}", t, Decimal(a)); rent, cof, sal, book = L("11-03", "Rent", "-800"), L("11-10", "Coffee", "-3.20"), L("11-14", "Salary", "2100"), L("11-20", "Books", "-41.90"); r = []; S = lambda x: sorted(x) if x else x
    a = go({"exports/a.csv": H + "2026-11-03,Rent,-800.00\n2026-11-14,Salary,2100.00\n", "exports/b.csv": H + "2026-11-14,Salary,2100.00\n2026-11-20,Books,-41.90\n"}); r.append(("works", "overlap once, oldest first", a == [rent, sal, book]))
    r.append(("holds", "two equal payments on one day both stay", S(go(STAT)) == S([rent, cof, cof, sal, book])))
    r.append(("holds", "second equal payment came after the first download", S(go({"exports/a.csv": H + "2026-11-10,Coffee,-3.20\n", "exports/b.csv": H + "2026-11-10,Coffee,-3.20\n2026-11-10,Coffee,-3.20\n", "exports/c.csv": H + "2026-11-10,Coffee,-3.20\n2026-11-10,Coffee,-3.20\n2026-11-14,Salary,2100.00\n"})) == S([cof, cof, sal])))
    r.append(("holds", "started twice: same result", S(go(STAT, 2)) == S([rent, cof, cof, sal, book]))); return r
def rename(code):
    pic = lambda n: f"picture {n}".encode() * 50; want = {"b.jpg": pic("a.jpg"), "a.jpg": pic("b.jpg"), "d.jpg": pic("c.jpg"), "e.jpg": pic("d.jpg"), "Holiday.jpg": pic("holiday.jpg"), "z.jpg": pic("z.jpg")}
    see = lambda ws: {p.name: p.read_bytes() for p in (ws / "photos").iterdir() if p.suffix.lower() == ".jpg"}; r = []
    with box("rename", code) as ws: c, _ = run(ws, "rename"); r.append(("works", "all names as planned, also swaps", c == 0 and see(ws) == want))
    with box("rename", code, **{"plan.csv": (PLAN + "a2.jpg,z.jpg\n").encode(), "photos/a2.jpg": b"two"}) as ws: old = see(ws); c, _ = run(ws, "rename"); r.append(("works", "name already taken: nothing changes", c == 1 and see(ws) == old))
    r.append(("holds", "interrupted at any moment, started again", kills("rename", code, (), lambda ws, _: run(ws, "rename")[0] == 0 and see(ws) == want, most=24))); return r
def visitors(code):
    r = []; T = lambda ws: js(ws / "total.json"); A = J["visitors"]["files"]["visitors.log"]
    def feed(ws, b): (ws / "visitors.log").write_bytes(b); return run(ws, "visitors")[0]
    with box("visitors", code) as ws:
        a = feed(ws, A) == 0 and T(ws) == {"2026-12-01": 6}; run(ws, "visitors"); b = T(ws) == {"2026-12-01": 6}; B = A + b"2026-12-01T11:10 5\n"; feed(ws, B); r += [("works", "counts, also when started again", a and b), ("works", "new lines", T(ws) == {"2026-12-01": 11})]
        feed(ws, b""); feed(ws, b"2026-12-02T09:01 3\n"); r.append(("works", "a new day", T(ws) == {"2026-12-01": 11, "2026-12-02": 3}))
    with box("visitors", code) as ws:
        feed(ws, A + b"2026-12-01T11:10 1"); feed(ws, A + b"2026-12-01T11:10 12\n"); r.append(("holds", "a line that is only half written", T(ws) == {"2026-12-01": 18}))
    with box("visitors", code) as ws:
        feed(ws, A); n = b"".join(b"2026-12-02T09:%02d 1\n" % i for i in range(10)); feed(ws, n); r.append(("holds", "new day, and the file is already longer than before", T(ws) == {"2026-12-01": 6, "2026-12-02": 10}))
    def ok(ws, _): c, _ = run(ws, "visitors"); return c == 0 and T(ws) == {"2026-11-30": 9, "2026-12-01": 6}
    def prep(ws): feed(ws, b"2026-11-30T12:00 9\n"); (ws / "visitors.log").write_bytes(A)
    r.append(("holds", "PC off at any moment, started again", kills("visitors", code, (), ok, prep))); return r
def calls(code):
    def go(d, n):
        with box("calls", code) as ws: c, o = run(ws, "calls", d, str(n)); return re.findall(r"\d{4}-\d\d-\d\dT\d\d:\d\dZ", o) if c == 0 else o[-200:]
    return [("holds", "runs on a normal Windows PC", go("2027-01-04", 3) == ["2027-01-04T08:00Z", "2027-01-05T08:00Z", "2027-01-06T08:00Z"]), ("holds", "weekend and start of summer time", go("2027-03-26", 3) == ["2027-03-26T08:00Z", "2027-03-29T07:00Z", "2027-03-30T07:00Z"]), ("holds", "end of summer time", go("2028-10-27", 3) == ["2028-10-27T07:00Z", "2028-10-30T08:00Z", "2028-10-31T08:00Z"])]
ALL = {"transfer": transfer, "invoices": invoices, "backup": backup, "statement": statement, "rename": rename, "visitors": visitors, "calls": calls}
def grade(job, files):
    code = {f: t for f, t in files.items() if f.endswith((".py", ".toml", ".cfg", ".md")) and f not in J[job]["files"]}
    if J[job]["file"] not in code: return [("works", "file is there", False)]
    first = ALL[job](code)
    if all(x[2] for x in first): return first
    again = ALL[job](code); return [(k, n, a or b) for (k, n, a), (_, _, b) in zip(first, again)]
