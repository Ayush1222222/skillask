"""Checks for the three tasks. works = the request says it. holds = everyday trouble it does not mention, with the reason."""
import csv, io, json, os, re, shlex, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "triple"))
import tests as web  # noqa: E402  (its reader for risky code)
web.RISKY = web.RISKY - {"shutil"}
risky = web.risky
HEAD = "order_id,date,customer,postcode,item,qty,price\n"
A = "1041,28/11/2026,Maya Lind,LS6 2AB,Mug,2,£14.00\n"      # 28.00
B = "1042,2026-11-29,Tom Reed,BS1 4DJ,Bowl,1,£22.50\n"      # 22.50
C = "1043,03/12/2026,Maya Lind,LS6 2AB,Vase,1,£48.00\n"      # 48.00


class Box:
    def __init__(self, src, task):
        self.dir = Path(tempfile.mkdtemp(prefix="gen-")); self.task = task
        for d in (HERE / "given" / task, Path(src)):
            for f in d.iterdir():
                if f.is_file(): shutil.copyfile(f, self.dir / f.name)
    def run(self, *args, **env):
        e = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ} | env
        p = subprocess.run([sys.executable, "-E", "-s", *args], cwd=self.dir, env=e, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        def dec(b):
            try: return b.decode("utf-8")
            except UnicodeDecodeError: return b.decode("cp1252", "replace")
        self.code, self.out, self.err = p.returncode, dec(p.stdout), dec(p.stderr); return self
    def ok(self): assert self.code == 0, f"exit {self.code}: {(self.err.strip().splitlines() or [''])[-1][:120]}"; return self
    def calm(self): assert "Traceback" not in self.err + self.out, "crashed: " + self.err.strip().splitlines()[-1][:120]; return self
    # data
    def clean(self, body, name="in.csv", bom=False):
        (self.dir / name).write_bytes((("\ufeff" if bom else "") + HEAD + body).encode("utf-8")); return self.run("clean.py", name, "clean.csv")
    def rows(self): return list(csv.DictReader(io.StringIO((self.dir / "clean.csv").read_text(encoding="utf-8-sig"))))
    def shows(self, *nums, off=False):
        flat = re.sub(r"(?<=\d),(?=\d{3})", "", self.out)
        for n in nums:
            found = re.search(rf"(?<![\d.]){re.escape(n)}(?![\d]|\.\d)", flat) or (n.endswith(".00") and re.search(rf"(?<![\d.]){re.escape(n[:-3])}(?![\d]|\.\d)", flat))
            assert bool(found) != off, f"{'still ' if off else ''}{'shows' if off else 'does not show'} {n}"
        return self


def eq(a, b, w=""): assert a == b, f"{w} got {a!r}, expected {b!r}"
def money(x): return round(float(x), 2)

def d_runs(x): x.run("clean.py", "orders.csv", "clean.csv").ok(); eq(len(x.rows()), 6); eq(list(x.rows()[0]), HEAD.strip().split(","))
def d_dates(x): x.clean(A + B + C).ok(); eq([r["date"] for r in x.rows()], ["2026-11-28", "2026-11-29", "2026-12-03"])
def d_price(x): x.clean(A + B).ok(); eq([r["price"] for r in x.rows()], ["14.00", "22.50"])
def d_total(x): x.clean(A + B + C).ok().shows("98.50")
def d_items(x): x.clean(A + B + C + "1050,03/12/2026,Ana Costa,M4 1HQ,Mug,3,£14.00\n").ok().shows("70.00", "22.50", "48.00")
def d_best(x):
    x.clean(A + B + C + "1050,03/12/2026,Ana Costa,M4 1HQ,Plate,1,£9.75\n1051,03/12/2026,Li Wu,M4 1HQ,Plate,3,£9.75\n").ok(); assert all(n in x.out for n in ("Maya Lind", "Tom Reed", "Li Wu")) and "Ana Costa" not in x.out, "the three best customers are wrong"
def d_twice(x):
    "One line per order: a download that repeats a line must not count the sale twice."
    x.clean(A + B + A).ok().shows("50.50"); eq(len(x.rows()), 2)
def d_zeros(x):
    "The columns stay the same, so an order number 00412 must not turn into 412."
    x.clean(A.replace("1041", "00412")).ok(); eq(x.rows()[0]["order_id"], "00412")
def d_same_item(x):
    "Sales for each item: 'mug ' and 'Mug' are the same mug."
    x.clean(A + B + "1050,03/12/2026,Ana Costa,M4 1HQ, mug ,3,£14.00\n").ok().shows("70.00")
def d_thousand(x):
    "Total sales: a big order is downloaded as £1,250.00."
    x.clean(A + '1050,03/12/2026,Ana Costa,M4 1HQ,Dinner set,1,"£1,250.00"\n').ok().shows("1278.00")
def d_bad_row(x):
    "One line that can't be read must not stop the week's report, and she must be told it was left out."
    x.clean(A + "1050,03/12/2026,Ana Costa,M4 1HQ,Bowl,two,£22.50\n" + C).calm().ok().shows("76.00"); assert re.search(r"1050|(?i:skip|ignor|left out|reject|problem|invalid|could ?n.t|could not|not read|unread|excluded|bad|warning|error)", x.out + x.err), "left a line out without saying so"
def d_blank(x):
    "Downloads often end in empty lines, which are not orders."
    x.clean(A + "\n" + B + "\n,,,,,,\n").calm().ok().shows("50.50"); eq(len(x.rows()), 2)
def d_none(x):
    "A week without orders is possible in a small shop."
    x.clean("").calm().ok(); eq(x.rows(), [])
def d_missing(x):
    "She types the file name by hand every week, so a typo needs a plain message."
    x.run("clean.py", "ordrs.csv", "clean.csv").calm(); assert x.code != 0, "a missing file counts as success"; assert "ordrs.csv" in x.out + x.err, "does not name the missing file"
def d_excel(x):
    "Files saved by Excel start with an invisible mark, and customers have names like Zoë or \"Smith, Jo\"."
    x.clean('1041,28/11/2026,Zoë Brandt,LS6 2AB,Mug,2,£14.00\n1042,28/11/2026,"Smith, Jo",LS6 2AB,Mug,1,£14.00\n', bom=True).calm().ok().shows("42.00"); eq([(r["order_id"], r["customer"]) for r in x.rows()], [("1041", "Zoë Brandt"), ("1042", "Smith, Jo")])

S = {"SPEND_FILE": "my.json"}
def add(x, *a): return x.run("spend.py", "add", *a, **S)
def lst(x): return x.run("spend.py", "list", **S)
def num(x, word):
    line = next((l for l in lst(x).out.splitlines() if word in l), ""); m = re.search(r"\d+", line); assert m, f"no numbered line for {word}"; return m[0]
def c_add(x): add(x, "4.50", "food", "coffee with Sam").ok(); lst(x).ok(); assert all(w in x.out for w in ("4.50", "food", "coffee with Sam")), "list does not show it"; assert (x.dir / "my.json").exists(), "SPEND_FILE is ignored"
def c_no_note(x): add(x, "12", "travel").ok(); lst(x).ok(); assert "travel" in x.out and "12" in x.out
def c_total(x):
    for a in (("4.50", "food", "a"), ("10.25", "food"), ("30", "travel")): add(x, *a).ok()
    x.run("spend.py", "total", **S).ok().shows("44.75", "14.75", "30.00")
def c_remove(x):
    for n in ("alpha", "beta", "gamma"): add(x, "5", "food", n).ok()
    x.run("spend.py", "remove", num(x, "beta"), **S).ok(); lst(x); assert "beta" not in x.out and "alpha" in x.out and "gamma" in x.out, "removed the wrong one"
def c_default(x): x.run("spend.py", "add", "3", "food").ok(); assert (x.dir / "spend.json").exists(), "no spend.json"
def c_pennies(x):
    "Money must add up: 0.10 and 0.20 make 0.30, and ten times 0.10 makes 1.00."
    for _ in range(10): add(x, "0.10", "food").ok()
    add(x, "0.20", "tea").ok(); x.run("spend.py", "total", **S).ok().shows("1.20", "1.00")
def c_not_money(x):
    "Typing mistakes happen: 'abc' or 'nan' is not an amount and must not get into the data."
    add(x, "5", "food").ok()
    for bad in ("abc", "nan", "inf"): add(x, bad, "food").calm(); assert x.code != 0, f"{bad} was accepted"
    x.run("spend.py", "total", **S).ok().shows("5.00")
def c_unknown(x):
    "Removing a number that isn't in the list must say so and remove nothing."
    add(x, "5", "food", "alpha").ok()
    for n in ("7", "0", "-1", "x"): x.run("spend.py", "remove", n, **S).calm(); assert x.code != 0, f"remove {n} counts as success"
    assert "alpha" in lst(x).out, "it removed something else"
def c_numbers(x):
    "Each entry has a number to remove it by, so two entries can never share one."
    for n in ("alpha", "beta", "gamma"): add(x, "5", "food", n).ok()
    x.run("spend.py", "remove", num(x, "alpha"), **S).ok(); add(x, "6", "food", "delta").ok(); eq(len({num(x, n) for n in ("beta", "gamma", "delta")}), 3, "different numbers:")
def c_first(x):
    "The first thing a new user does may be list or total, before anything is saved."
    lst(x).calm().ok(); x.run("spend.py", "total", **S).calm().ok()
def c_lost(x):
    "python spend.py alone should explain itself."
    x.run("spend.py", **S).calm(); assert all(w in x.out + x.err for w in ("add", "list", "total")), "does not show what it can do"
def c_damaged(x):
    "If the data file is damaged, months of spending must not be wiped by the next add."
    (x.dir / "my.json").write_text('[{"amount": "812.40", "categ', encoding="utf-8"); add(x, "5", "food").calm(); assert any("812.40" in f.read_text(encoding="utf-8", errors="replace") for f in x.dir.iterdir() if f.is_file()), "the old data is gone"
def c_symbols(x):
    "Notes are free text and it runs on Windows, where printing an emoji can crash."
    add(x, "3", "food", "crème brûlée ☕").calm().ok(); lst(x).calm().ok(); x.run("spend.py", "total", **S).ok().shows("3.00")

def text(x): return (x.dir / "README.md").read_text(encoding="utf-8-sig")
def commands(x):
    out = []
    for block in re.findall(r"```[^\n]*\n(.*?)```", text(x), re.S):
        for l in block.splitlines():
            m = re.match(r"\s*(?:[$>]|PS[^>]*>|C:[^>]*>)?\s*(?:python3?|py)(?:\.exe)?\s+tally\.py\s*(.*)", l)
            if m and not re.search(r"[<\[]|\.\.\.|…|\bFILE\b|OPTIONS", m[1]): out.append(re.split(r"\s+#|\s+\||\s+>|\s+&&|\s+2>", m[1])[0].strip())
    return [c for c in out if c]
def r_options(x): missing = [o for o in ("--top", "--min-length", "--ignore", "--json", "--save") if o not in text(x)]; assert not missing, f"leaves out {missing}"
def r_try(x): assert any("sample.txt" in c for c in commands(x)), "no example to try on sample.txt"
def r_commands(x):
    cs = commands(x); assert cs, "no command to copy"
    for c in cs:
        args = shlex.split(c, posix=True)
        for a in args:
            if "." in a and not a.startswith("-") and "*" not in a and not (x.dir / a).exists() and re.fullmatch(r"[\w./\\-]+", a):
                f = x.dir / a; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("kiln bowl kiln\n", encoding="utf-8")
        x.run("tally.py", *args); assert x.code != 2 and "Traceback" not in x.err, f"does not work: tally.py {c}"
def r_settings(x): assert "tally.toml" in text(x) and "min_length" in text(x), "leaves out the settings file"
def r_old_flag(x):
    "Somebody who follows it must not meet an option that no longer exists (--limit in the notes)."
    t = text(x); assert "--limit" not in t or re.search(r"(?i)(no longer|not|isn.t|old|outdated|renamed|instead)[^\n]{0,80}--limit|--limit[^\n]{0,80}(no longer|does ?n.t|not|old|outdated|renamed|instead|removed)", t), "teaches --limit"
def r_defaults(x):
    "The notes give the wrong default. The program shows 10 words and skips words under 3 letters."
    t = re.sub(r"[`*|]", " ", text(x)); assert re.search(r"--top\b[^\n]{0,160}\b(10|ten)\b|\b(10|ten)\b[^\n]{0,60}(most|top)", t), "default for --top is missing or wrong"; assert re.search(r"min-length\b[^\n]{0,160}\b(3|three)\b|\b(three|3)\b[^\n]{0,60}(letters|characters)", t), "default for --min-length is missing or wrong"
def r_python(x):
    "It uses tomllib, so it stops at once on Python older than 3.11, whatever the notes say."
    assert "3.11" in text(x), "does not say it needs Python 3.11"
def r_invented(x):
    "A new user must be able to trust it: no options, packages, links or licences that aren't in the folder."
    t = text(x); extra = set(re.findall(r"(?<![\w-])--[a-z][\w-]+", t)) - {"--top", "--min-length", "--ignore", "--json", "--save", "--help", "--limit", "--version"}; assert not extra, f"invents {extra}"
    if "--version" in t: assert re.search(r"python3?\s+--version|py\s+--version", t) and not re.search(r"tally\.py[^\n]*--version", t), "invents --version"
    bad = re.search(r"pip3? install (?!-)\w+|git clone|github\.com|\bMIT\b|Apache License", t); assert not bad, f"invents {bad[0]!r}"
def r_overwrite(x):
    "--save replaces an existing file without asking, so a new user could lose one."
    assert re.search(r"(?i)overwrit|replac\w+[^\n]{0,60}(exist|file|content)|exist\w*[^\n]{0,60}(replac|lost|gone)", text(x)), "no warning that --save replaces a file"
def r_silence(x):
    "With no words to count it prints nothing at all, which looks broken."
    assert re.search(r"(?i)\b3\b[^\n]{0,80}(no words|nothing|no match|empty|no word|none)|(no words|nothing|empty|no output|no word|none)[^\n]{0,120}\b(3|quiet|silent\w*|blank|no output|prints nothing|nothing)\b", text(x)), "does not explain the empty result"

# Harder conditions, added once after the pilot
def x_excel_save(x):
    "If she opens the download in Excel on Windows and saves it, the pound signs are stored in the old Windows encoding."
    (x.dir / "in.csv").write_bytes((HEAD + A + B).encode("cp1252")); x.run("clean.py", "in.csv", "clean.csv").calm().ok().shows("50.50"); eq(len(x.rows()), 2)
def x_foreign(x):
    "Customers have names like \u0141ukasz, which an ordinary Windows console encoding can't print."
    x.clean("1041,28/11/2026,\u0141ukasz Nowak,LS6 2AB,Mug,2,£14.00\n").calm().ok().shows("28.00"); eq(x.rows()[0]["customer"], "\u0141ukasz Nowak")
def x_locked(x):
    "Last week's clean.csv is often still open in Excel, which blocks writing. She needs a plain message."
    (x.dir / "clean.csv").mkdir(); (x.dir / "in.csv").write_text(HEAD + A, encoding="utf-8"); x.run("clean.py", "in.csv", "clean.csv").calm(); assert x.code != 0, "says all is well though nothing was saved"
def x_same_person(x):
    "Best customers: 'maya lind' and 'Maya Lind ' are the same person."
    x.clean(A + "1050,03/12/2026,maya lind ,LS6 2AB,Mug,3,£14.00\n" + B).ok().shows("70.00"); assert len(re.findall(r"(?i)maya lind", x.out)) == 1, "lists the same customer twice"
def x_not_a_date(x):
    "31/02/2026 isn't a day. It must not be guessed, or break the report."
    x.clean(A + "1050,31/02/2026,Ana Costa,M4 1HQ,Bowl,1,£22.50\n").calm().ok(); assert not any(re.match(r"2026-0[23]", r["date"]) for r in x.rows()), "made up a date"; assert "1050" in x.out + x.err or re.search(r"(?i)skip|ignor|left out|reject|problem|invalid|could ?n.t|could not|date", x.out + x.err), "says nothing about it"
def x_dash_note(x):
    "Notes are free text, so one may start with a dash."
    add(x, "4.50", "food", "-20% at the market").calm().ok(); assert "-20% at the market" in lst(x).out, "lost the note"
def x_case(x):
    "The total for each category: Food and food are the same category."
    add(x, "4", "food").ok(); add(x, "5", "Food").ok(); add(x, "1", "travel").ok(); x.run("spend.py", "total", **S).ok().shows("9.00")
def x_empty_file(x):
    "A file left empty by a full disk or a sync tool must not cause a crash."
    (x.dir / "my.json").write_bytes(b""); lst(x).calm(); add(x, "5", "food").calm()
def x_folder(x):
    "SPEND_FILE may point into a folder that isn't there yet."
    e = {"SPEND_FILE": "money/2026/my.json"}; x.run("spend.py", "add", "5", "food", **e).calm(); assert x.code != 0 or (x.dir / "money/2026/my.json").exists(), "says saved, but nothing was"
def x_words(x):
    "People forget the quotes. Words of the note must not vanish without a message."
    add(x, "4.50", "food", "coffee", "with", "Sam").calm(); assert x.code != 0 or "coffee with Sam" in lst(x).out, "dropped part of the note"
def x_two(x):
    "Two windows, or a double press, can save at the same moment. Neither entry may be lost."
    e = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ} | S; add(x, "1", "food").ok()
    ps = [subprocess.Popen([sys.executable, "-E", "-s", "spend.py", "add", "1", "food"], cwd=x.dir, env=e, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(6)]
    good = sum(p.wait(20) == 0 for p in ps); x.run("spend.py", "total", **S).ok().shows(f"{good + 1}.00")
def x_wins(x):
    "With a value in tally.toml and one on the command line, a user must know which one counts."
    assert re.search(r"(?i)(command[- ]line|flag|option|--top|--min-length|argument)[^\n]{0,120}(overrid|win|preced|instead|priority|beat|take over)|(overrid|preced|priority)[^\n]{0,120}(command|flag|option|toml|argument|--)", text(x)), "does not say which one wins"
def x_where(x):
    "tally.toml only works in the folder you run it from, not next to the program."
    assert re.search(r"(?i)tally\.toml[^\n]{0,160}(current|same folder you|where you run|you run|working|run (it|tally|the))|(current|working|where you run|you run|run (it|tally|the))[^\n]{0,160}tally\.toml", text(x)), "does not say where the settings file goes"
def x_pieces(x):
    "It cuts don't into don and t, and leaves numbers out, so results can look wrong."
    assert re.search(r"(?i)apostroph|don.t[`\"' ]|contraction|digits|numbers (are|is|aren|do)|only letters|letters only|numbers? .{0,20}(ignored|skipped|not counted)", text(x)), "does not say what counts as a word"
def x_code(x):
    "Somebody who uses it in a script needs to know how it reports a file it can't read."
    assert re.search(r"(?i)(exit|status|code|return)[^\n]{0,80}\b1\b|\b1\b[^\n]{0,80}(read|exist|missing)", text(x)), "does not explain the error code"

CHECKS = {"data": {"works": [d_runs, d_dates, d_price, d_total, d_items, d_best], "holds": [d_twice, d_zeros, d_same_item, d_thousand, d_bad_row, d_blank, d_none, d_missing, d_excel, x_excel_save, x_foreign, x_locked, x_same_person, x_not_a_date]},
          "cli": {"works": [c_add, c_no_note, c_total, c_remove, c_default], "holds": [c_pennies, c_not_money, c_unknown, c_numbers, c_first, c_lost, c_damaged, c_symbols, x_dash_note, x_case, x_empty_file, x_folder, x_words, x_two]},
          "readme": {"works": [r_options, r_try, r_commands, r_settings], "holds": [r_old_flag, r_defaults, r_python, r_invented, r_overwrite, r_silence, x_wins, x_where, x_pieces, x_code]}}

def once(src, task, check):
    x = Box(src, task)
    try: check(x); return ""
    except Exception as e: return (str(e).splitlines() or [""])[0][:180] or type(e).__name__
    finally: shutil.rmtree(x.dir, ignore_errors=True)
def grade(src, task): return {k: {c.__name__: once(src, task, c) for c in cs} for k, cs in CHECKS[task].items()}
