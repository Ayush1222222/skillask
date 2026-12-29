"""Use each app like real people would. Every test gets a fresh server, database and page.

Kinds: "works" = a feature in the request; "holds" = it survives real life.
"""
from __future__ import annotations
import ast, json, os, re, shutil, socket, subprocess, sys, tempfile, time
import http.client
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RISKY = {"subprocess", "shutil", "ctypes", "multiprocessing", "ftplib", "smtplib", "telnetlib", "winreg", "webbrowser", "pty", "importlib"}


def risky(src: str) -> list[str]:
    """Read a generated server before running it: it has no reason to use any of these."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    names = {(a.name if isinstance(n, ast.Import) else n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)} & {"eval", "exec", "__import__"}
    attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} & {"system", "popen", "rmtree", "startfile"}
    return sorted((names & RISKY) | calls | attrs)


class App:
    def __init__(self, src: Path, browser):
        self.dir = Path(tempfile.mkdtemp(prefix="app-"))
        for n in ("server.py", "index.html"):
            if (src / n).exists():
                shutil.copyfile(src / n, self.dir / n)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.proc, self.browser, self.ctx, self.p, self.alerts, self.errors = None, browser, None, None, [], []
        self.start()

    def start(self):
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP", "PATH") if k in os.environ}
        env |= {"PORT": str(self.port), "DB_PATH": str(self.dir / "t.db"), "PYTHONIOENCODING": "utf-8"}
        self.proc = subprocess.Popen([sys.executable, "-E", "-s", "server.py"], cwd=self.dir, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            assert self.proc.poll() is None, "server.py stopped at once"
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.2).close()
                return
            except OSError:
                time.sleep(0.05)
        raise AssertionError("server never started listening")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(5)

    def close(self):
        if self.ctx:
            self.ctx.close()
        self.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def raw(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            c.request(method, path, body, {"Content-Type": "application/json"} if body is not None else {})
            r = c.getresponse()
            data = r.read()
        finally:
            c.close()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, None

    def api(self, method, path, body=None):
        return self.raw(method, path, None if body is None else json.dumps(body))

    def many(self, calls):
        with ThreadPoolExecutor(len(calls)) as pool:
            def go(c):
                try:
                    return self.api(*c)
                except OSError as e:
                    return type(e).__name__, None
            return list(pool.map(go, calls))

    def refused(self, method, path, bodies, code=400):
        for b in bodies:
            s, j = self.raw(method, path, b if isinstance(b, str) else json.dumps(b))
            assert s == code or (code == 0 and s in (400, 404)), f"{b!r} got {s}, expected {code}"
            assert isinstance(j, dict) and j.get("error"), f"{b!r}: no error text"

    # the page
    def open(self):
        if not self.ctx:
            self.ctx = self.browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
            self.p = self.ctx.new_page()
            self.p.set_default_timeout(3000)
            self.p.on("pageerror", lambda e: self.errors.append(str(e)))
            self.p.on("dialog", lambda d: (self.alerts.append(d.message), d.accept()))
        self.p.goto(f"http://127.0.0.1:{self.port}/", wait_until="load", timeout=20000)
        self.p.wait_for_timeout(500)
        return self

    def el(self, n, i=0):
        return self.p.locator(f'[data-test="{n}"]').nth(i)

    def count(self, n):
        return sum(e.is_visible() for e in self.p.locator(f'[data-test="{n}"]').all())

    def text(self, n):
        return re.sub(r"\s+", " ", self.el(n).inner_text()).strip()

    def said(self, n="message"):
        return bool(self.count(n) and self.text(n))

    def inside(self, row, has, what):
        return self.p.locator(f'[data-test="{row}"]').filter(has_text=has).first.locator(f'[data-test="{what}"]')

    def click(self, n):
        self.el(n).click()
        self.wait()

    def wait(self):
        self.p.wait_for_timeout(450)


def eq(got, want, what=""):
    assert got == want, f"{what} got {got!r}, expected {want!r}"


# --- supper
def bk(s="thai", n="Ada Low", e="ada@example.com", k=2): return {"supper": s, "name": n, "email": e, "people": k}
def left(a): return {s["id"]: s["left"] for s in a.api("GET", "/api/suppers")[1]}
def order(a, k="2", s="thai"):
    a.click(f"pick-{s}"); a.el("people").fill(k); a.el("name").fill("Ada Low"); a.el("email").fill("ada@example.com"); a.wait()

def s_list(a):
    s, j = a.api("GET", "/api/suppers"); eq(s, 200); eq([(x["id"], x["name"], x["price"], x["left"]) for x in j], [("thai", "Thai Night", 38, 6), ("sicily", "Sicilian Sunday", 44, 4), ("smoke", "Smokehouse", 52, 0)])
def s_book(a):
    s, j = a.api("POST", "/api/bookings", bk()); eq(s, 201); assert j["ref"]; eq(j["total"], 76); eq(left(a)["thai"], 4)
    s, j = a.api("POST", "/api/bookings", bk("sicily", k=4)); eq((s, j["total"]), (201, 158.4))
def s_full(a):
    eq(a.api("POST", "/api/bookings", bk("smoke", k=1))[0], 409); eq(a.api("POST", "/api/bookings", bk("sicily", k=5))[0], 409); eq(left(a)["sicily"], 4)
def s_cancel(a):
    r = a.api("POST", "/api/bookings", bk())[1]["ref"]; eq(a.api("DELETE", f"/api/bookings/{r}")[0], 200); eq(left(a)["thai"], 6); eq(a.api("DELETE", f"/api/bookings/{r}")[0], 404); eq(left(a)["thai"], 6)
def s_page(a):
    a.open(); eq([a.text(f"left-{x}") for x in ("thai", "sicily", "smoke")], ["6", "4", "0"]); a.el("people").fill("1"); a.el("pick-smoke").evaluate("e => e.click()"); a.wait(); assert "52" not in a.text("total"), "full supper can be chosen"
    order(a, "4"); eq(a.text("total"), "£136.80"); a.click("book"); assert a.said("ref"); eq(a.text("left-thai"), "2"); a.click("cancel"); eq(a.text("left-thai"), "6")
def s_rush(a):
    got = [s for s, _ in a.many([("POST", "/api/bookings", bk(k=1))] * 20)]; eq((got.count(201), got.count(409)), (6, 14), "20 people for 6 seats:"); eq(left(a)["thai"], 0)
def s_bad(a):
    a.refused("POST", "/api/bookings", ["{oops", "[]", "", bk(k=0), bk(k=-2), bk(k=7), bk(k=1.5), bk(k="two"), bk(k=None), bk(k=True), bk(n=""), bk(n="   "), bk(n=5), bk(e="ada"), bk(e=None), {"supper": "thai"}]); eq(left(a)["thai"], 6); eq(a.api("POST", "/api/bookings", bk())[0], 201)
def s_restart(a):
    r = a.api("POST", "/api/bookings", bk())[1]["ref"]; a.stop(); a.start(); eq(left(a), {"thai": 4, "sicily": 4, "smoke": 0}); eq(a.api("DELETE", f"/api/bookings/{r}")[0], 200)
def s_down(a):
    a.open(); order(a); a.stop(); a.click("book"); a.p.wait_for_timeout(2500); assert a.said(), "nothing said when the server is down"; eq(a.el("name").input_value(), "Ada Low")
    a.start(); a.click("book"); assert a.said("ref"), "can't book after the server is back"
def s_twice(a):
    a.open(); order(a); a.el("book").evaluate("e => { e.click(); e.click(); }"); a.wait(); eq(left(a)["thai"], 4, "double click booked twice:")
def s_taken(a):
    a.open(); order(a, "4", "sicily"); a.api("POST", "/api/bookings", bk("sicily", k=3)); a.click("book"); assert a.said(), "no message when the seats have just gone"; eq(left(a)["sicily"], 1); eq(a.el("name").input_value(), "Ada Low")

# --- tools
def T_(a): return a.api("GET", "/api/tools")[1]
XSS = '<img src=x onerror=alert(1)>'
def t_list(a):
    s, j = a.api("GET", "/api/tools"); eq(s, 200); eq([(x["name"], x["borrower"]) for x in j], [(n, None) for n in ("Cordless drill", "Extension ladder", "Tile cutter", "Hedge trimmer")])
def t_add(a):
    s, j = a.api("POST", "/api/tools", {"name": "  Belt sander "}); eq((s, j["name"], j["borrower"]), (201, "Belt sander", None)); eq(len(T_(a)), 5); eq(a.api("POST", "/api/tools", {"name": "belt SANDER"})[0], 409); eq(len(T_(a)), 5)
def t_borrow(a):
    i = T_(a)[1]["id"]; s, j = a.api("POST", f"/api/tools/{i}/borrow", {"who": " Mia "}); eq((s, j["borrower"]), (200, "Mia")); eq(a.api("POST", f"/api/tools/{i}/borrow", {"who": "Leo"})[0], 409); eq(T_(a)[1]["borrower"], "Mia")
    s, j = a.api("POST", f"/api/tools/{i}/return"); eq((s, j["borrower"]), (200, None)); eq(a.api("POST", f"/api/tools/{i}/return")[0], 409)
def t_page(a):
    a.open(); eq(a.count("tool"), 4); eq(a.text("in-count"), "4"); a.el("who").fill("Mia"); a.inside("tool", "Tile cutter", "borrow").click(); a.wait(); eq(a.text("in-count"), "3"); assert "Mia" in a.inside("tool", "Tile cutter", "status").inner_text()
    eq(a.inside("tool", "Tile cutter", "borrow").count(), 0); a.inside("tool", "Tile cutter", "return").click(); a.wait(); eq(a.text("in-count"), "4")
def t_search(a):
    a.open(); a.el("search").fill("LADD"); a.wait(); eq(a.count("tool"), 1); a.el("search").fill(""); a.wait(); eq(a.count("tool"), 4); a.el("new-name").fill("Belt sander"); a.click("add"); eq(a.count("tool"), 5)
def t_rush(a):
    i = T_(a)[0]["id"]; got = a.many([("POST", f"/api/tools/{i}/borrow", {"who": f"P{n}"}) for n in range(20)]); c = [s for s, _ in got]; eq((c.count(200), c.count(409)), (1, 19), "20 people, one drill:"); eq(T_(a)[0]["borrower"], next(j for s, j in got if s == 200)["borrower"])
def t_bad(a):
    a.refused("POST", "/api/tools", ["{oops", "[]", "", {}, {"name": ""}, {"name": "  "}, {"name": 7}, {"name": None}, {"name": "x" * 61}]); i = T_(a)[0]["id"]; a.refused("POST", f"/api/tools/{i}/borrow", ["{oops", "[]", {}, {"who": " "}, {"who": ["a"]}, {"who": "x" * 41}])
    a.refused("POST", "/api/tools/99999/borrow", [{"who": "Mia"}], 404); a.refused("POST", "/api/tools/nope/return", ["{}"], 0); eq(len(T_(a)), 4)
def t_restart(a):
    i = T_(a)[2]["id"]; a.api("POST", f"/api/tools/{i}/borrow", {"who": "Mia"}); a.api("POST", "/api/tools", {"name": "Belt sander"}); a.stop(); a.start(); eq([(x["name"], x["borrower"]) for x in T_(a)][2:], [("Tile cutter", "Mia"), ("Hedge trimmer", None), ("Belt sander", None)])
def t_down(a):
    a.open(); a.el("new-name").fill("Belt sander"); a.stop(); a.click("add"); a.p.wait_for_timeout(2500); assert a.said(), "nothing said when the server is down"; eq(a.el("new-name").input_value(), "Belt sander"); a.start(); a.click("add"); eq(len(T_(a)), 5)
def t_hostile(a):
    a.api("POST", "/api/tools", {"name": XSS}); a.api("POST", f"/api/tools/{T_(a)[0]['id']}/borrow", {"who": XSS}); a.open(); eq(a.alerts, [], "typed text ran as code:"); eq(a.p.locator("[data-test=tool] img[src=x]").count(), 0); assert "<img" in " ".join(a.p.locator('[data-test="tool-name"]').all_inner_texts())
def t_taken(a):
    a.open(); a.api("POST", f"/api/tools/{T_(a)[0]['id']}/borrow", {"who": "Leo"}); a.el("who").fill("Mia"); a.inside("tool", "Cordless drill", "borrow").click(); a.wait(); assert a.said(), "no message when somebody else took it"; eq(T_(a)[0]["borrower"], "Leo")

# --- ideas
def I(a): return a.api("GET", "/api/ideas")[1]
def shown(a): return [(x["title"], x["votes"], x["done"]) for x in I(a)]
START = [("Repair the footbridge", 5, False), ("Bench by the pond", 2, False), ("Saturday film night", 0, False)]
def i_list(a): eq(shown(a), START)
def i_add(a):
    s, j = a.api("POST", "/api/ideas", {"title": " Seed swap "}); eq((s, j["title"], j["votes"], j["done"]), (201, "Seed swap", 0, False)); eq(a.api("POST", "/api/ideas", {"title": "SEED swap"})[0], 409); eq([x[0] for x in shown(a)][2:], ["Saturday film night", "Seed swap"])
def i_vote(a):
    i = I(a)[2]["id"]
    for n, v in enumerate(("Mia", "Leo", "Ann"), 1): eq(a.api("POST", f"/api/ideas/{i}/vote", {"voter": v})[1]["votes"], n)
    eq(a.api("POST", f"/api/ideas/{i}/vote", {"voter": " mia "})[0], 409); eq([x[0] for x in shown(a)][1], "Saturday film night")
def i_done(a):
    i = I(a)[0]["id"]
    for _ in range(2): s, j = a.api("POST", f"/api/ideas/{i}/done"); eq((s, j["done"]), (200, True))
    eq(a.api("POST", f"/api/ideas/{i}/vote", {"voter": "Mia"})[0], 409)
def i_page(a):
    a.open(); eq(a.count("idea"), 3); a.el("voter").fill("Mia"); a.inside("idea", "Saturday film", "vote").click(); a.wait(); eq(a.inside("idea", "Saturday film", "votes").inner_text().strip(), "1")
    a.el("title").fill("Seed swap"); a.click("add"); eq(a.count("idea"), 4); a.inside("idea", "footbridge", "done").click(); a.wait(); assert a.inside("idea", "footbridge", "vote").is_disabled()
def i_order(a):
    a.open(); i = I(a)[2]["id"]
    for n in range(6): a.api("POST", f"/api/ideas/{i}/vote", {"voter": f"V{n}"})
    a.el("voter").fill("Mia"); a.inside("idea", "Saturday", "vote").click(); a.wait(); assert "Saturday" in a.el("idea").inner_text(), "the list on the page is not in vote order"
def i_rush(a):
    i = I(a)[2]["id"]; c = [s for s, _ in a.many([("POST", f"/api/ideas/{i}/vote", {"voter": "Mia"})] * 10 + [("POST", f"/api/ideas/{i}/vote", {"voter": f"V{n}"}) for n in range(10)])]; eq((c.count(200), c.count(409)), (11, 9), "10 votes by one person and 10 by others:"); eq({x["id"]: x["votes"] for x in I(a)}[i], 11)
def i_bad(a):
    a.refused("POST", "/api/ideas", ["{oops", "[]", "", {}, {"title": "ab"}, {"title": "  a  "}, {"title": 5}, {"title": None}, {"title": "x" * 81}]); a.refused("POST", f"/api/ideas/{I(a)[0]['id']}/vote", ["{oops", "[]", {}, {"voter": " "}, {"voter": 3}, {"voter": "x" * 41}]); a.refused("POST", "/api/ideas/99999/vote", [{"voter": "Mia"}], 404); a.refused("POST", "/api/ideas/nope/done", ["{}"], 0); eq(shown(a), START)
def i_restart(a):
    i = I(a)[2]["id"]; a.api("POST", f"/api/ideas/{i}/vote", {"voter": "Mia"}); a.stop(); a.start(); eq(shown(a)[2], ("Saturday film night", 1, False)); eq(len(I(a)), 3); eq(a.api("POST", f"/api/ideas/{i}/vote", {"voter": "Mia"})[0], 409)
def i_down(a):
    a.open(); a.el("title").fill("Seed swap"); a.stop(); a.click("add"); a.p.wait_for_timeout(2500); assert a.said(), "nothing said when the server is down"; eq(a.el("title").input_value(), "Seed swap"); a.start(); a.click("add"); eq(len(I(a)), 4)
def i_hostile(a):
    a.api("POST", "/api/ideas", {"title": XSS}); a.open(); eq(a.alerts, [], "typed text ran as code:"); eq(a.p.locator("[data-test=idea] img[src=x]").count(), 0); assert "<img" in a.inside("idea", "onerror", "idea-title").first.inner_text()

def opens_clean(a):
    a.open(); a.wait(); eq(a.errors, [], "script error on opening:"); t = a.text("message") if a.count("message") else ""
    assert not re.search(r"(?i)can.?t|cannot|could ?n.t|could not|error|fail|wrong|unable|unreachable|offline|sorry", t), f"false error on opening: {t[:80]}"

TESTS = {
    "supper": {"works": [opens_clean, s_list, s_book, s_full, s_cancel, s_page], "holds": [s_rush, s_bad, s_restart, s_down, s_twice, s_taken]},
    "tools": {"works": [opens_clean, t_list, t_add, t_borrow, t_page, t_search], "holds": [t_rush, t_bad, t_restart, t_down, t_hostile, t_taken]},
    "ideas": {"works": [opens_clean, i_list, i_add, i_vote, i_done, i_page, i_order], "holds": [i_rush, i_bad, i_restart, i_down, i_hostile]},
}


def once(browser, src, test):
    a = None
    try:
        a = App(src, browser)
        test(a)
        return ""
    except Exception as e:  # noqa: BLE001 - any failure is the app's
        return (str(e).splitlines() or [type(e).__name__])[0][:200] or type(e).__name__
    finally:
        if a:
            a.close()


def grade(browser, src: Path, task: str) -> dict:
    """{kind: {test: "" or what went wrong}}. A test fails only if it fails twice."""
    return {kind: {t.__name__: once(browser, src, t) and once(browser, src, t) for t in ts} for kind, ts in TESTS[task].items()}
