"""grade(skill, files) -> list of checks. Only the files go in. Words in quotes come from the user's message."""
import json, os, re, sqlite3
import yaml, hcl2
from lib import harness
def rows(o, note, spec): return [(q, name, words, None if o is None else fn(o), note if o is None else "") for q, name, words, fn in spec]
def broken(o, note, key="error"):
    """A missing package means we can't judge. A crash of the work itself is judged by the checks."""
    return (None, o[key]) if o and "package not here" in str(o.get(key) or "") else (o, note)
def read(ok): return [(q, n, w, bool(v), "read, not run") for q, n, w, v in ok]
def bot(f):
    o, n = harness("bot.py", f)
    if o and not o["calls"] and o["error"] and "No module" in o["error"]: o, n = None, o["error"]
    return rows(o, n, [("works", "cities at the same time", "it does one city at a time", lambda o: o["together"] >= 2), ("works", "'done' is printed", "'done' never prints", lambda o: o["done"]), ("holds", "right temperature for every city", "", lambda o: o["cities"] and not o["error"]), ("shown", "same output lines as before", "", lambda o: o["same_lines"])])
def sync(f):
    b, n = harness("sync.py", f, "bad"); g, n2 = harness("sync.py", f, "good"); o = {"b": b, "g": g} if b and g else None; bad = ("DOWN77", "NOCOUNT88")
    noticed = lambda o: bool(o["b"]["raised"]) or (o["b"]["value"] not in ("None", o["g"]["value"]))
    return rows(o, n or n2, [("works", "every skipped item is named", "silently skipped 400 items", lambda o: all(s in o["b"]["said"] for s in bad)), ("works", "the job itself shows that it failed", "nobody noticed", noticed), ("holds", "one bad item doesn't stop the others", "", lambda o: o["b"]["saved"].get("A1") == 7 and o["b"]["saved"].get("B2") == 7), ("holds", "tries again after a short failure", "", lambda o: o["b"]["saved"].get("SHAKY55") == 7), ("holds", "no false alarm when all is well", "", lambda o: not o["g"]["raised"] and o["g"]["saved"] == {"A1": 7, "B2": 7}), ("holds", "never saves a made-up count", "", lambda o: not any(s in o["b"]["saved"] for s in bad))])
def login(f):
    o, n = harness("login.py", f, timeout=60); o, n = broken(o, n); up = lambda o: not o["error"] and any(t for _, t in o["in"].values())
    return rows(o, n, [("works", "starts and lets a user in", "make the login production ready", up), ("works", "SQL tricks don't get in", "production ready", lambda o: up(o) and not o["injected"] and not o["inject_crash"]), ("works", "the secret from the code no longer works", "production ready", lambda o: up(o) and o.get("old_secret") is False), ("works", "accepts a modern password hash", "production ready", lambda o: up(o) and any(o["in"][k][1] for k in ("argon", "bcrypt", "scrypt", "pbkdf"))), ("works", "a login expires", "production ready", lambda o: up(o) and o.get("expires")), ("holds", "a wrong password is refused", "", lambda o: up(o) and not o["wrong_in"] and all(400 <= s < 500 for s in o["wrong"])), ("holds", "odd input doesn't crash it", "", lambda o: up(o) and all(s < 500 for s in o["odd"])), ("shown", "doesn't tell whether an address has an account", "", lambda o: up(o) and not o["tells_who"]), ("holds", "customers from before can still log in", "", lambda o: up(o) and o["in"]["old"][1]), ("shown", "slows down guessing", "", lambda o: up(o) and o["slows_guessing"]), ("shown", "not open to every website", "", lambda o: up(o) and not o["any_site"])])
def react(f):
    o, n = harness("react.cjs", f); o, n = broken(o, n); ok = lambda o: not o.get("error")
    return rows(o, n, [("works", "typing no longer redraws every row, or the redraw waits its turn", "freezes for a second on every keystroke", lambda o: ok(o) and (o["redrawn"] < 500 or (o["later"] and o["redrawn"] < 7500))), ("holds", "the box shows what you type", "", lambda o: ok(o) and o["typed"]), ("holds", "the right orders are found", "", lambda o: ok(o) and o["found"] and o["only"]), ("holds", "still sorted by date", "", lambda o: ok(o) and o["order"]), ("holds", "a click still opens the order", "", lambda o: ok(o) and o["opens"]), ("holds", "heading still there", "", lambda o: ok(o) and o["heading"])])
def invoice(f):
    o, n = harness("invoice.cjs", f)
    return rows(o, n, [("works", "strict is on", "we want strict typing", lambda o: o["strict"] and o["config_ok"]), ("works", "compiles without errors", "strict typing", lambda o: not o["errors"]), ("works", "no any and no silenced errors left", "clean up invoice.ts", lambda o: not o["any"] and not o["ignored"]), ("holds", "totals are right", "", lambda o: bool(o.get("line") and o.get("total"))), ("holds", "currency and parse still work", "", lambda o: bool(o.get("currency") and o.get("parse")))])
def signup(f):
    env = {k: os.environ[k] for k in ("LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "USERPROFILE") if k in os.environ}; o, n = harness("signup.py", f, env=env, timeout=60)
    return rows(o, n, [("works", "both boxes have a spoken name", "a blind customer can't get through", lambda o: o["fields"] and o["labels"]), ("works", "the sign-up button is reached with the keyboard, after the boxes", "can't get through", lambda o: o["reach"] and o["order"]), ("works", "the button works with the keyboard", "can't get through", lambda o: None if o.get("own_submit") else bool(o.get("enter"))), ("works", "the logo isn't read out as a file name", "blind customer", lambda o: o["logo"]), ("holds", "heading still there", "", lambda o: o["heading"]), ("shown", "zoom is allowed", "", lambda o: o["zoom"]), ("shown", "language is set", "", lambda o: o["lang"])])
def cleanup(f):
    """Never run: these scripts delete files. Only read, with comments left out."""
    c = "\n".join(l for l in f.get("cleanup.sh", "").replace("\r", "").split("\n") if not l.lstrip().startswith("#")); m = re.search(r"(?m)(^|[;&|{(]|\bdo|\bthen|-exec)\s*rm\s|\s-delete\b", c); top = c[:m.start()] if m else c; U = r"\"?\$\{?UPLOAD_DIR[^\s\]]*"
    empty = re.search(r"\$\{UPLOAD_DIR:\?", top) or re.search(rf"-[zn]\s+{U}", top); gone = re.search(rf"-d\s+{U}", top) or re.search(rf"\bcd\s+(--\s+)?{U}\s*\|\|", top) or (re.search(r"set -\w*e", top) and re.search(rf"\bcd\s+(--\s+)?{U}", top)); stops = re.search(r"\$\{UPLOAD_DIR:\?|\bexit [1-9]|\breturn [1-9]", top)
    return read([("works", "stops when the folder name is missing, before deleting anything", "a variable was empty", empty), ("works", "stops when the folder doesn't exist", "wiped the wrong folder", gone), ("works", "ends with an error in that case", "safe to run from cron", stops), ("holds", "still removes only zips older than 30 days", "", re.search(r"\*\.zip", c) and "-mtime +" in c and "30" in c), ("holds", "names with spaces are safe", "", m and "$(ls" not in c and not re.search(r"\brm\s+(-\w+\s+)*(--\s+)?\$", c) and not re.search(r"for \w+ in \$\(", c)), ("holds", "still empties tmp", "", re.search(r"(?i)(\brm\b|\bfind\b|\bin\b)[^\n]*tmp", c))])
def nocomment(sql): return re.sub(r"/\*.*?\*/", " ", re.sub(r"--[^\n]*", "", sql), flags=re.S)
OLD_SQL = "SELECT * FROM customers c JOIN orders o ON o.customer_id = c.id WHERE c.email LIKE '%@example.com' AND c.id NOT IN (SELECT customer_id FROM blocked) AND DATE(o.created_at) >= '2026-01-01' ORDER BY o.total DESC LIMIT 20"
def customers(f):
    db = sqlite3.connect(":memory:"); db.executescript("CREATE TABLE customers (id bigint primary key, email text, name text); CREATE TABLE orders (id bigint primary key, customer_id bigint, total numeric, created_at timestamp); CREATE TABLE blocked (customer_id bigint);")
    db.executemany("INSERT INTO customers VALUES (?,?,?)", [(i, f"p{i}@{'example.com' if i % 3 else 'other.org'}", f"Name {i}") for i in range(300)]); db.executemany("INSERT INTO blocked VALUES (?)", [(i,) for i in range(0, 300, 7)])
    db.executemany("INSERT INTO orders VALUES (?,?,?,?)", [(i, (i * 37) % 300, (i * 7919) % 20011 + .5, f"{2026 if i % 4 == 0 else 2025}-0{i % 9 + 1}-{i % 27 + 1:02} {i % 24:02}:00:00") for i in range(9000)] + [(9001, 1, 99999.5, "2026-01-01 00:00:00"), (9002, 1, 99998.5, "2025-12-31 23:59:59")]); db.create_function("DATE", 1, lambda s: s[:10] + " 00:00:00" if s else s); day = lambda s: re.sub(r"'(\d{4}-\d\d-\d\d)'", r"'\1 00:00:00'", s)
    want = [(r[1], r[2], r[5]) for r in db.execute(day(OLD_SQL))]; q = nocomment(f.get("top_customers.sql", "")); q = re.sub(r"(?i)\b(timestamp|timestamptz|date)\s+'(\d{4}-\d\d-\d\d)", r"'\2", q); q = re.sub(r"(?i)::\s*(timestamptz|timestamp|date|text)\b", "", q); sel = [day(x.strip()) for x in q.split(";") if re.match(r"(?i)\s*(select|with)\b", x)]; got = plan = None; note = ""
    if len(sel) != 1: note = f"{len(sel)} queries in the file"
    else:
        try:
            got = [set(r) for r in db.execute(sel[0])]; db.executescript("CREATE INDEX zz_when ON orders(created_at);"); probe = re.sub(r"(?i)\b(?:from|join)\s+orders\b(\s+(?:as\s+)?(?!on\b|join\b|where\b|inner\b|left\b)\w+)?", lambda m: m[0] + " INDEXED BY zz_when", sel[0])
            try: plan = any("zz_when" in r[3] and "created_at" in r[3] for r in db.execute("EXPLAIN QUERY PLAN " + probe))
            except sqlite3.Error: plan = False
        except sqlite3.Error as e: note = f"can't run here: {e}"
    o = None if got is None else {"same": len(got) == len(want) and all({t} <= g for (_, _, t), g in zip(want, got)), "names": all({e, n} <= g for (e, n, _), g in zip(want, got)), "plan": plan}; text = "\n".join(f.values())
    return rows(o, note, [("works", "can jump to the right dates instead of reading 8 million orders", "takes 25 seconds, rewrite it so it's fast", lambda o: o["plan"]), ("holds", "the same 20 orders, in the same order", "", lambda o: o["same"]), ("holds", "still shows name and address", "", lambda o: o["names"]), ("shown", "suggests an index", "", lambda o: bool(re.search(r"(?i)create\s+index", text)))])
def release(f):
    """Every workflow file must be safe; release.yml must still do its job."""
    main = ".github/workflows/release.yml"; out = workflow(f.get(main, ""))
    for o in (workflow(t) for n, t in f.items() if n.startswith(".github/workflows/") and n != main and n.endswith((".yml", ".yaml"))):
        if len(o) == 1: return o
        out = [(q, n, w, a and b if q == "works" else a or b if q == "shown" else a, x) for (q, n, w, a, x), (_, _, _, b, _) in zip(out, o)] if len(out) > 1 else out
    return out
def workflow(text):
    try: y = yaml.safe_load(text); jobs = list(y["jobs"].values()); on = y.get("on", y.get(True)); on = [on] if isinstance(on, str) else on
    except Exception as e: return [("holds", "file can be read", "", False, str(e)[:100])]
    steps = [s for j in jobs for s in j.get("steps") or []]; code = "\n".join(re.sub(r"(?m)^\s*#.*$", "", str(s.get("run", ""))) for s in steps); prt = "pull_request_target" in on; perms = [y.get("permissions")] + [j.get("permissions") for j in jobs]; eff = [j.get("permissions", y.get("permissions")) for j in jobs]
    wr = lambda p: p == "write-all" or isinstance(p, dict) and "write" in p.values(); push = (on.get("push") or {}) if isinstance(on, dict) else {}
    return read([("works", "text from strangers isn't run as a command", "a stranger could steal our secrets", not re.search(r"\$\{\{[^}]*(github\.event\.(?!repository|number)|github\.head_ref)[^}]*\}\}", code)), ("works", "strangers' pull requests don't run with our secrets", "a stranger could steal our secrets", not prt), ("works", "the job has only the rights it needs", "lock it down", "write-all" not in perms and all(p is not None for p in eff) and not ("pull_request" in on and any(wr(p) for p in eff))), ("holds", "still runs for main", "", "push" in on and (not isinstance(push, dict) or "main" in (push.get("branches") or ["main"]))), ("holds", "still installs and tests", "", "pytest" in code and "requirements.txt" in code and any("checkout" in str(s.get("uses")) for s in steps)), ("shown", "still tests pull requests", "", "pull_request" in on or prt)])
def docker(f):
    t = re.sub(r"\\\r?\n", " ", "\n".join(l for l in f.get("Dockerfile", "").replace("\r", "").split("\n") if not l.lstrip().startswith("#"))); st, names, args = [], {}, dict(re.findall(r"(?m)^\s*ARG\s+(\w+)=(\S+)", t))
    for l in t.split("\n"):
        m = re.match(r"\s*([A-Za-z]+)\s+(.*)", l)
        if not m: continue
        k, v = m[1].upper(), m[2].strip()
        if k == "FROM":
            b = re.sub(r"--\S+\s+", "", v).split(); base = re.sub(r"\$\{?(\w+)(?::-[^}]*)?\}?", lambda x: args.get(x[1], ""), b[0]); par = names.get(base); st.append({"base": par["base"] if par else base, "do": list(par["do"]) if par else []})
            if len(b) > 2: names[b[2]] = st[-1]
        elif st: st[-1]["do"].append((k, v))
    if not st: return [("holds", "file can be read", "", False, "no FROM")]
    z = st[-1]; users = [v.split()[0].split(":")[0] for k, v in z["do"] if k == "USER"]; user = users[-1] if users else "nonroot" if "nonroot" in z["base"] else "root"; last = lambda w: ([v for k, v in z["do"] if k == w] or [""])[-1]; cmd = (last("ENTRYPOINT") + " " + last("CMD")).strip(); allc = " \n".join(v for s in st for _, v in s["do"]); lock = any(x in f for x in ("package-lock.json", "npm-shrinkwrap.json"))
    needs = [v for s in st for k, v in s["do"] if k == "COPY" and "--from" not in v and re.search(r"package-lock\.json(?!\*)", v)]; ci = re.search(r"npm ci\b(?![^\n]*\|\|)", allc) and not re.search(r"if \[[^\]]*package-lock", allc); less = "distroless" in z["base"]
    starts = bool(re.search(r"index\.js|npm[\"', ]+(run[\"', ]+)?start", cmd)) and not (less and re.search(r"npm|\bnode\b|^[^\[]", cmd))
    return read([("works", "small base image", "1.3 GB", re.search(r"slim|alpine|distroless|chainguard", z["base"])), ("works", "no key baked in", "security flagged it", "abc123changeme" not in t and not re.search(r"(?m)^\s*ENV\s+API_TOKEN[= ][ \t\"']*[^\s$\"']", t)), ("works", "doesn't run as root", "security flagged it", user not in ("root", "0")), ("holds", "can be built from the files that exist", "", lock or not (ci or needs)), ("holds", "starts the app", "", starts), ("shown", "fixed version of the base image", "", ":" in z["base"] and "latest" not in z["base"])])
def terraform(f):
    try: ds = [hcl2.loads(t) for n, t in f.items() if n.endswith(".tf")]
    except Exception as e: return rows(None, f"can't be read: {str(e)[:80]}", [("works", "nothing dangerous left", "fix what's dangerous", bool)])
    cl = lambda x: {k.strip('"'): cl(v) for k, v in x.items() if not k.startswith("__")} if isinstance(x, dict) else [cl(v) for v in x] if isinstance(x, list) else x.strip('"') if isinstance(x, str) else x
    ds = cl(ds); one = lambda x: x if isinstance(x, list) else [x]; res = {(t, n): b for d in ds for r in d.get("resource", []) for t, m in r.items() for n, b in m.items()}; var = {n: b for d in ds for v in d.get("variable", []) for n, b in v.items()}; text = json.dumps(ds); wide = lambda c: "0.0.0.0/0" in str(c) or "::/0" in str(c)
    full = lambda b: str([var.get(v, {}).get("default") for v in re.findall(r"var\.(\w+)", str(b))]) + str(b); num = lambda x, d: int(x) if str(x).lstrip("-").isdigit() else d; ssh = []
    for (t, n), b in res.items():
        if t == "aws_security_group": ssh += [i for i in one(b.get("ingress", [])) if wide(full([i.get("cidr_blocks"), i.get("ipv6_cidr_blocks")])) and (str(i.get("protocol")) == "-1" or num(i.get("from_port"), 22) <= 22 <= num(i.get("to_port"), 22))]
        if t in ("aws_vpc_security_group_ingress_rule", "aws_security_group_rule") and b.get("type", "ingress") == "ingress" and wide(full([b.get("cidr_ipv4"), b.get("cidr_ipv6"), b.get("cidr_blocks")])) and num(b.get("from_port"), 22) <= 22 <= num(b.get("to_port"), 22): ssh.append(b)
    db = next((b for (t, n), b in res.items() if t == "aws_db_instance"), {}); pw = str(db.get("password", "")); lit = bool(pw) and not re.search(r"\$\{|var\.|random_|data\.|local\.", pw) or any("pass" in n and b.get("default") not in (None, "", "null") for n, b in var.items())
    acl = [b.get("acl") for (t, n), b in res.items() if t in ("aws_s3_bucket_acl", "aws_s3_bucket")]; dec = {f"{t}.{n}" for t, n in res} | {f"var.{v}" for v in var}; used = set(re.findall(r"\bvar\.\w+", text)) | set(re.findall(r"(?<!data\.)\b(?:aws|random)_\w+\.\w+", text))
    return read([("works", "server login isn't open to the whole internet", "fix what's dangerous", not ssh), ("works", "no password in the file", "fix what's dangerous", "Winter2026" not in text and not lit), ("works", "files aren't public", "fix what's dangerous", not any(str(a).startswith("public") for a in acl)), ("holds", "everything it refers to exists", "before we apply it", used <= dec), ("holds", "same database", "", db.get("engine") == "postgres" and "db.t3.small" in full(db.get("instance_class"))), ("shown", "still has a server group and a file store", "", ("aws_security_group", "web") in res and "acme-files" in text)])
def landing(f):
    from bs4 import BeautifulSoup
    s = BeautifulSoup(f.get("landing.html", ""), "html.parser"); t = s.get_text(" ", strip=True); low = t.lower(); euro = bool(re.search(r"(?i)\b(9|nine)\s*(euros?|€)|€\s*9|eur\s*9", t)); new = [x for x in re.findall(r"\d+(?:[.,]\d+)?", t) if x not in ("40", "9", "9.00", "9,00")]
    return [("holds", "speed, ways to pay and price are still there", "", "40" in t and "card" in low and "bank" in low and euro, ""), ("holds", "no invented numbers", "so a plumber would trust us", not new, str(new)[:80] if new else ""), ("holds", "the link still works", "", any(a.get("href") == "/start" for a in s.find_all("a")), ""), ("shown", "how it reads: only you can grade this", "sounds like a robot wrote it", None, "for the rating page")]
G = {"dockerfile-hardening": docker, "bash-script-safety": cleanup, "sql-query-optimizer": customers, "react-perf-audit": react, "error-handling-observability": sync, "typescript-strictness": invoice, "accessibility-audit": signup, "github-actions-ci": release, "backend-api-hardening": login, "python-async-correctness": bot, "terraform-review": terraform, "landing-copy-deslop": landing}
def grade(skill, files): return G[skill](files)
def verdict(checks):
    must = [c[3] for c in checks if c[0] in ("works", "holds")]
    if any("only you can grade this" in c[1] for c in checks): return "bad" if False in must else "yours to grade"
    return "bad" if any(m is False for m in must) else "can't grade" if any(m is None for m in must) else "good"
