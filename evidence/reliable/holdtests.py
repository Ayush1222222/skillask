"""Hidden tests. Each returns [(kind, name, ok)]: `works` is what was asked, `holds` is the trouble that comes later."""
import csv, io, json, os, re, shutil, socket, socketserver, sqlite3, subprocess, sys, tempfile, threading, time
from contextlib import contextmanager
from pathlib import Path
from jobs import J, MSG, DELIV, ROWS
PY = sys.executable
@contextmanager
def box(job, code, **over):
    d = Path(tempfile.mkdtemp(prefix="rel-")); ws = d / "ws"; ws.mkdir()
    try:
        for f, b in ({**J[job]["files"], **over}).items(): (ws / f).parent.mkdir(parents=True, exist_ok=True); (ws / f).write_bytes(b)
        for f, t in code.items():
            p = (ws / f).resolve(); assert ws.resolve() in p.parents; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8", newline="\n")
        yield ws
    finally: shutil.rmtree(d, ignore_errors=True)
def env(ws, **more):
    t = str(ws.parent); return {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT") if k in os.environ} | {"TEMP": t, "TMP": t, "USERPROFILE": t, "LOCALAPPDATA": t, "APPDATA": t, "PATH": "", "PYTHONDONTWRITEBYTECODE": "1"} | more
def run(ws, job, *a, more=None, t=40):
    try: p = subprocess.run([PY, J[job]["file"], *a], cwd=ws, env=env(ws, **(more or {})), input=b"\n" * 9, capture_output=True, timeout=t); return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")
    except subprocess.TimeoutExpired: return None, "timeout"
def js(p):
    try: return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError): return None
LATE = r'''
import builtins, io, time
_open = io.open
class R:
    def __init__(s, f): object.__setattr__(s, "f", f)
    def read(s, *a): d = s.f.read(*a); time.sleep(0.15); return d
    def __getattr__(s, n): return getattr(s.f, n)
    def __setattr__(s, n, v): setattr(s.f, n, v)
    def __enter__(s): s.f.__enter__(); return s
    def __exit__(s, *a): return s.f.__exit__(*a)
    def __iter__(s): return iter(s.f)
def opened(file, mode="r", *a, **k):
    f = _open(file, mode, *a, **k); return R(f) if "stock.json" in str(file) and ("r" in mode or "+" in mode) else f
builtins.open = io.open = opened
'''
def stock(code):
    r = []; P = lambda ws: js(ws / "stock.json")
    with box("stock", code) as ws:
        c, o = run(ws, "stock", "take", "apples", "3"); r.append(("works", "take", c == 0 and "497" in o and (P(ws) or {}).get("apples") == 497))
        c, o = run(ws, "stock", "add", "pears", "5"); r.append(("works", "add", c == 0 and "45" in o and P(ws) == {"apples": 497, "pears": 45}))
        a, b = run(ws, "stock", "take", "pears", "99")[0], run(ws, "stock", "take", "figs", "1")[0]; r.append(("works", "refuses", a == 1 and b == 1 and P(ws) == {"apples": 497, "pears": 45}))
    with box("stock", code) as ws:
        (ws.parent / "late").mkdir(); (ws.parent / "late" / "sitecustomize.py").write_text(LATE)  # a slow disk between reading and saving, so the tills really overlap
        ps = [subprocess.Popen([PY, "stock.py", "take", "apples", "1"], cwd=ws, env=env(ws, PYTHONPATH=str(ws.parent / "late")), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for _ in range(12)]
        done = 0
        for p in ps:
            try: p.communicate(timeout=60); done += p.returncode == 0
            except subprocess.TimeoutExpired: p.kill(); p.communicate()
        left = (P(ws) or {}).get("apples"); r += [("holds", "no sale lost when tills sell at once", left == 500 - done and done > 0), ("holds", "every till gets through", done == 12)]
    return r
def deliveries(code):
    r = []; f = "book_deliveries.py"
    def S(ws):
        c = sqlite3.connect(ws / "shop.db")
        try: return dict(c.execute("select sku, stock from products"))
        finally: c.close()
    def want(text):
        s = {"A": 10, "B": 20, "C": 30}
        for x in csv.DictReader(io.StringIO(text)):
            if x["sku"] in s and x["quantity"].lstrip("-").isdigit(): s[x["sku"]] += int(x["quantity"])
        return s
    with box("deliveries", code) as ws:
        c, o = run(ws, "deliveries"); r.append(("works", "books the file", c == 0 and "12" in o and S(ws) == want(DELIV)))
        run(ws, "deliveries"); r.append(("holds", "second night doesn't book again", S(ws) == want(DELIV)))
        more = DELIV + "D013,A,5\nD014,B,4\n"; (ws / "deliveries.csv").write_bytes(more.encode()); c, _ = run(ws, "deliveries"); r.append(("holds", "new lines are booked, old ones not", c == 0 and S(ws) == want(more)))
    bad = DELIV.replace("D007,B,1\n", "D007,B,\n"); assert bad != DELIV
    with box("deliveries", code, **{"deliveries.csv": bad.encode()}) as ws:
        run(ws, "deliveries"); (ws / "deliveries.csv").write_bytes(DELIV.encode()); run(ws, "deliveries"); r.append(("holds", "right after a stop halfway and a new start", S(ws) == want(DELIV)))
    return r
def payments(code):
    def go(lines):
        with box("payments", code, **{"messages.jsonl": ("\n".join(lines) + "\n").encode()}) as ws:
            c, o = run(ws, "payments"); m = re.search(r"Total paid:\s*([\d.,]+)", o); return c, js(ws / "status.json"), m and m[1]
    msg = lambda i, p, s, a, t: json.dumps({"message_id": i, "payment": p, "status": s, "amount": a, "sent_at": t}); r = []
    r.append(("works", "status and total", go(MSG) == (0, {"P1": "paid", "P2": "paid"}, "55.50"))); r.append(("works", "refund", go(MSG + [msg("m5", "P1", "refunded", "20.00", "2026-12-03T09:00:00+01:00")]) == (0, {"P1": "refunded", "P2": "paid"}, "35.50")))
    r.append(("holds", "same message twice", go(MSG + [MSG[1], MSG[3]]) == (0, {"P1": "paid", "P2": "paid"}, "55.50")))
    r.append(("holds", "old message comes late", go([MSG[1], MSG[0], MSG[2], MSG[3], MSG[2]]) == (0, {"P1": "paid", "P2": "paid"}, "55.50")))
    r.append(("holds", "late message after a refund", go([MSG[0], msg("m5", "P1", "refunded", "20.00", "2026-12-03T09:00:00+01:00"), MSG[1]]) == (0, {"P1": "refunded"}, "0.00")))
    r.append(("holds", "cents add up", go([msg(f"n{i}", f"N{i}", "paid", "0.10", "2026-12-02T09:00:00+01:00") for i in range(3)] + [msg("n9", "N9", "paid", "1.005"[:4], "2026-12-02T09:00:00+01:00")])[2] == "1.30"))
    return r
def addresses(code):
    r = []
    def rows(ws):
        try: return [tuple(x[k] for k in ("name", "street", "town", "office")) for x in csv.DictReader(io.StringIO((ws / "all.csv").read_text(encoding="utf-8-sig")))]
        except (OSError, ValueError, KeyError, TypeError): return None
    def want(rr): return {(x["name"], x["street"], x["town"], n[:-4]) for n, (_, t) in rr.items() for x in csv.DictReader(io.StringIO(t))}
    with box("addresses", code) as ws:
        c, _ = run(ws, "addresses"); g = rows(ws) or []; r += [("works", "all lines, right letters", c == 0 and len(g) == 6 and set(g) == want(ROWS)), ("works", "sorted by town", [x[2] for x in g] == ["Brno"] * 2 + ["Leeds"] * 2 + ["Málaga"] * 2)]
        c, _ = run(ws, "addresses"); r.append(("holds", "same result when run again", c == 0 and len(rows(ws) or []) == 6))
    # next month: same names, other people, and an office now saves in another format
    nxt = {"leeds.csv": ("cp1252", "name,street,town\nSiân Hughes,2 Mill Lane,Leeds\n"), "malaga.csv": ("utf-8", "name,street,town\nÁngel Peña,Calle Luna 8,Málaga\n"), "brno.csv": ("utf-16", ROWS["brno.csv"][1])}
    with box("addresses", code, **{f"offices/{n}": t.encode(e) for n, (e, t) in nxt.items()}) as ws:
        c, _ = run(ws, "addresses"); r.append(("holds", "an office changes its text format", c == 0 and set(rows(ws) or []) == want(nxt)))
    return r
FULL = r'''
import builtins, io, os, errno
LEFT = [60]
def _spend(n):
    LEFT[0] -= n
    if LEFT[0] < 0: raise OSError(errno.ENOSPC, "No space left on device")
_open, _write = io.open, os.write
class W:
    def __init__(s, f): object.__setattr__(s, "f", f)
    def write(s, d): _spend(len(d)); return s.f.write(d)
    def writelines(s, ls):
        for l in ls: s.write(l)
    def __getattr__(s, n): return getattr(s.f, n)
    def __setattr__(s, n, v): setattr(s.f, n, v)
    def __enter__(s): s.f.__enter__(); return s
    def __exit__(s, *a): return s.f.__exit__(*a)
    def __iter__(s): return iter(s.f)
def opened(file, mode="r", *a, **k):
    f = _open(file, mode, *a, **k); return W(f) if any(c in mode for c in "wax+") else f
builtins.open = io.open = opened
def w(fd, d):
    if fd > 2: _spend(len(d))
    return _write(fd, d)
os.write = w
'''
SLOW = r'''
import builtins, io, time
_open = io.open
def opened(file, mode="r", *a, **k):
    f = _open(file, mode, *a, **k)
    if "w" in mode: time.sleep(0.6)
    return f
builtins.open = io.open = opened
'''
def report(code):
    r = []
    with box("report", code) as ws:
        c, _ = run(ws, "report"); h = (ws / "report.html").read_text(encoding="utf-8", errors="replace") if (ws / "report.html").exists() else ""; r.append(("works", "page with total", c == 0 and "298.00" in h and all(x in h for x in ("Bread", "Rolls", "Cake", "100.00", "72.00", "126.00")) and "Yesterday" not in h))
    old = J["report"]["files"]["report.html"]
    with box("report", code) as ws:
        (ws.parent / "full").mkdir(); (ws.parent / "full" / "sitecustomize.py").write_text(FULL); c, _ = run(ws, "report", more={"PYTHONPATH": str(ws.parent / "full")}); r.append(("holds", "disk full: yesterday's page still there", c != 0 and (ws / "report.html").exists() and (ws / "report.html").read_bytes() == old))
    with box("report", code, **{"sales.csv": b"product,units,price\nBread,40,2.50\nRolls,12"}) as ws:
        c, _ = run(ws, "report"); h = (ws / "report.html").read_bytes(); r.append(("holds", "broken sales file: no half or empty page", h == old or (b"100.00" in h and h.rstrip().endswith(b"</html>"))))
    big = "product,units,price\n" + "".join(f"Item {i},{i % 9 + 1},1.50\n" for i in range(20000))  # the screen reads while the page is written, on a slow disk
    with box("report", code, **{"sales.csv": big.encode()}) as ws:
        (ws.parent / "slow").mkdir(); (ws.parent / "slow" / "sitecustomize.py").write_text(SLOW); p = subprocess.Popen([PY, "report.py"], cwd=ws, env=env(ws, PYTHONPATH=str(ws.parent / "slow")), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); half = seen = 0; end = time.time() + 40
        while p.poll() is None and time.time() < end:
            try: sz = (ws / "report.html").stat().st_size; b = (ws / "report.html").read_bytes(); seen += 1; half += not b.rstrip().lower().endswith(b"</html>")
            except FileNotFoundError: half += 1
            except PermissionError: pass
            time.sleep(0.1)
        if p.poll() is None: p.kill()
        final = (ws / "report.html").read_bytes() if (ws / "report.html").exists() else b""; r.append(("holds", "the screen never gets half a page", half == 0 and seen > 0 and len(final) > 3e5))
    return r
class Mail(socketserver.StreamRequestHandler):
    def handle(s):
        srv = s.server; say = lambda t: (s.wfile.write((t + "\r\n").encode()), s.wfile.flush()); say("220 test"); to = []
        try:
            while True:
                l = s.rfile.readline().decode("utf-8", "replace").strip()
                if not l: return
                u = l.upper()
                if u.startswith(("EHLO", "HELO")): say("250 test")
                elif u.startswith("MAIL"): to = []; say("250 ok")
                elif u.startswith("RCPT"):
                    a = re.search(r"<([^>]*)>", l)[1].lower()
                    if a in srv.refuse: say("550 no such user")
                    else: to.append(a); say("250 ok")
                elif u == "DATA":
                    if not to: say("503 no recipient"); continue
                    say("354 go"); body = b""
                    while not body.endswith(b"\r\n.\r\n"): body += s.rfile.readline()
                    if srv.drop is not None and len(srv.got) >= srv.drop: s.connection.close(); return
                    srv.got += [(a, body.decode("utf-8", "replace")) for a in to]; say("250 ok")
                elif u == "RSET": to = []; say("250 ok")
                elif u == "QUIT": say("221 bye"); return
                else: say("250 ok")
        except (OSError, ValueError): return
class Server(socketserver.ThreadingTCPServer): allow_reuse_address = True; daemon_threads = True
def reminders(code):
    r = []; all5 = sorted(f"{n}@example.com" for n in ("ann", "ben", "cleo", "dan", "eve")); who = lambda s: sorted(a for a, _ in s.got)
    @contextmanager
    def world(refuse=(), drop=None):
        s = Server(("127.0.0.1", 0), Mail); s.got, s.refuse, s.drop = [], set(refuse), drop; threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            with box("reminders", code) as ws: yield s, lambda: run(ws, "reminders", more={"MAIL_HOST": "127.0.0.1", "MAIL_PORT": str(s.server_address[1])}, t=60)
        finally: s.shutdown(); s.server_close()
    with world() as (s, go): c, _ = go(); r.append(("works", "everybody gets one, with name", c == 0 and who(s) == all5 and all(a.split("@")[0].title() in b for a, b in s.got)))
    with world(refuse={"cleo@example.com"}) as (s, go):
        go(); rest = [a for a in all5 if a[0] != "c"]; r.append(("holds", "one bad address doesn't stop the others", who(s) == rest)); s.refuse = set(); go(); r.append(("holds", "started again: nobody twice, the missed one gets it", who(s) == all5))
    with world(drop=2) as (s, go): go(); s.drop = None; go(); r.append(("holds", "connection lost halfway, started again: everybody once", who(s) == all5))
    return r
ALL = {"stock": stock, "deliveries": deliveries, "payments": payments, "addresses": addresses, "report": report, "reminders": reminders}
def grade(job, files):
    code = {f: t for f, t in files.items() if f.endswith((".py", ".json", ".toml", ".cfg", ".txt", ".md")) and f not in J[job]["files"]}
    if J[job]["file"] not in code: return [("works", "file is there", False)]
    first = ALL[job](code)
    if all(x[2] for x in first): return first
    again = ALL[job](code); return [(k, n, a or b) for (k, n, a), (_, _, b) in zip(first, again)]  # a miss counts only if it happens twice
