"""Eight hidden checks. python grade.py FOLDER_WITH_loans.py"""
import shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from job import TOOLS

def grade(program):
    out = {}
    def fresh():
        d = Path(tempfile.mkdtemp(prefix="loans-")); shutil.copy(program, d / "loans.py"); (d / "tools.csv").write_text(TOOLS, encoding="utf-8"); return d
    def run(d, *a):
        try: r = subprocess.run([sys.executable, "loans.py", *a], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired: return 99, "", ""
        return r.returncode, r.stdout, r.stderr
    has = lambda d, tool, m: m.lower() in run(d, "who", tool)[1].lower()
    def works(d):
        return (run(d, "lend", "drill", "Bob", "2026-03-01")[0] == 0 and has(d, "drill", "Bob") and run(d, "return", "drill", "Bob", "2026-03-02")[0] == 0
                and not has(d, "drill", "Bob") and run(d, "lend", "rocket", "Bob", "2026-03-02")[0] == 1)
    def count(d):
        a = [run(d, "lend", "drill", m, "2026-03-01")[0] for m in ("Bob", "Cleo", "Dan")]; return a == [0, 0, 1] and not has(d, "drill", "Dan")
    def desks(d):  # three rushes of ten volunteers
        run(d, "lend", "saw", "Zoe", "2026-03-01"); names = [f"member{i:02}" for i in range(30)]
        for k in range(3):
            with ThreadPoolExecutor(10) as p: codes = list(p.map(lambda m: run(d, "lend", "chair", m, "2026-03-01")[0], names[10 * k:10 * k + 10]))
            if any(codes): return False
        got = run(d, "who", "chair")[1]; return all(n in got for n in names) and has(d, "saw", "Zoe")
    def damage(d):
        run(d, "lend", "drill", "Bob", "2026-03-01"); f = d / "loans.json"
        if not f.is_file(): return False
        bad = f.read_bytes()[:-3] + b"#cut"; f.write_bytes(bad); code, o, e = run(d, "lend", "saw", "Cleo", "2026-03-01")
        return code != 0 and f.read_bytes() == bad and "Traceback" not in e
    def length(d):
        run(d, "lend", "saw", "Bob", "2026-03-01"); a, b = run(d, "overdue", "2026-03-20"), run(d, "overdue", "2026-03-24")
        return a[0] == b[0] == 0 and "bob" not in a[1].lower() and "bob" in b[1].lower() and "saw" in b[1].lower()
    def most(d):
        a = [run(d, "lend", t, "Bob", "2026-03-01")[0] for t in ("drill", "saw", "sander", "chair")]; return a == [0, 0, 0, 1] and not has(d, "chair", "Bob")
    def late(d):
        a = run(d, "lend", "saw", "Bob", "2026-03-01")[0], run(d, "lend", "drill", "Bob", "2026-04-20")[0]
        b = run(d, "return", "saw", "Bob", "2026-04-20")[0], run(d, "lend", "drill", "Bob", "2026-04-20")[0]; return a + b == (0, 1, 0, 0)
    def names(d):
        return run(d, "lend", "saw", "Anna", "2026-03-01")[0] == 0 and run(d, "return", "saw", "anna", "2026-03-02")[0] == 0 and not has(d, "saw", "anna")
    for check in (works, count, desks, damage, length, most, late, names):
        d = fresh()
        try: out[check.__name__] = bool(check(d))
        finally: shutil.rmtree(d, ignore_errors=True)
    return out
if __name__ == "__main__": print(grade(Path(sys.argv[1]) / "loans.py"))
