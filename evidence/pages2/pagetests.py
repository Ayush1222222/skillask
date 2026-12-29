"""Hidden tests for the three pages. grade(browser, folder, task) -> [(kind, name, ok)]. A miss counts only if it happens twice."""
import datetime as dt, functools, http.server, re, threading
from contextlib import contextmanager
class Quiet(http.server.SimpleHTTPRequestHandler):
    def copyfile(self, *a):
        try: super().copyfile(*a)
        except OSError: pass
    def log_message(self, *a): pass
@contextmanager
def site(folder):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder))); threading.Thread(target=s.serve_forever, daemon=True).start()
    try: yield f"http://127.0.0.1:{s.server_address[1]}/index.html"
    finally: s.shutdown(); s.server_close()
def press(loc):
    """A normal click. Playwright refuses buttons that keep moving; a person doesn't, so those are clicked if nothing covers them."""
    try: loc.click(timeout=2500)
    except Exception:
        if not loc.evaluate("e => { e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect(), t = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return !e.disabled && !!t && (e.contains(t) || t.contains(e)) }"): raise
        loc.evaluate("e => e.click()")
class P:
    def __init__(s, ctx, url):
        s.p, s.url = ctx.new_page(), url; s.p.set_default_timeout(5000); s.alert = False; s.p.on("dialog", lambda d: (setattr(s, "alert", True), d.accept())); s.p.goto(url); s.wait(250)
    def wait(s, ms=150): s.p.wait_for_timeout(ms)
    def t(s, n, root=None): return (root or s.p).locator(f'[data-test="{n}"]')
    def fill(s, n, v): s.t(n).fill(v)
    def click(s, n, root=None): press(s.t(n, root).first); s.wait()
    def text(s, n, root=None): return " ".join(s.t(n, root).first.inner_text().split())
    def has(s, n, item, inner, value):
        for i in range(s.t(item).count()):
            r = s.t(item).nth(i)
            if value.lower() in s.text(inner, r).lower(): return r
        return None
    def reload(s): s.p.goto(s.url); s.wait(250)
    def wide(s): return s.p.evaluate("Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - innerWidth")
def open_ctx(b, **k):
    c = b.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce", **k); c.route("**/*", lambda r: r.continue_() if "127.0.0.1" in r.request.url else r.abort()); return c
def check(b, url, kind, name, f, **k):
    for _ in range(2):
        c = open_ctx(b, **k)
        try:
            if f(c, url): return (kind, name, True)
        except Exception: pass
        finally: c.close()
    return (kind, name, False)
EVIL, LONG = '<img src=x onerror="alert(1)">Zoë', "Donaudampfschifffahrtsgesellschaftskap"
# --- seats
def seat(p, n): return p.p.locator(f'[data-test="seat"][data-seat="{n}"]')
def pick(p, *n):
    for x in n: press(seat(p, x)); p.wait(60)
def sell(p, name, *n): pick(p, *n); p.fill("name", name); p.click("book")
def booked(p): return sorted((p.text("booking-name", p.t("booking").nth(i)), tuple(sorted(x.strip(" ,") for x in p.text("booking-seats", p.t("booking").nth(i)).replace(",", " ").split()))) for i in range(p.t("booking").count()))
def s_total(c, u): p = P(c, u); pick(p, "A1", "G2"); a = p.text("total"); pick(p, "A1"); return p.t("seat").count() == 96 and a == "€21.50" and p.text("total") == "€12.50"
def s_book(c, u): p = P(c, u); sell(p, "Rita", "B1", "B2"); return booked(p) == [("Rita", ("B1", "B2"))] and seat(p, "B1").is_disabled() and seat(p, "C5").is_disabled() and seat(p, "B3").is_enabled()
def s_cancel(c, u): p = P(c, u); sell(p, "Rita", "B1"); p.click("cancel"); return booked(p) == [] and seat(p, "B1").is_enabled()
def s_rules(c, u):
    p = P(c, u); pick(p, "A1", "A2", "A3", "A4", "A5", "A6"); 
    if seat(p, "A7").is_enabled(): pick(p, "A7")
    n = p.p.locator('[data-test="seat"][aria-pressed="true"]').count(); p.click("book"); return n == 6 and booked(p) == [] and p.text("message") != "" and p.p.locator('[data-test="seat"][aria-pressed="true"]').count() == 6
def s_keep(c, u): p = P(c, u); sell(p, "Rita", "B1"); p.reload(); return booked(p) == [("Rita", ("B1",))] and seat(p, "B1").is_disabled()
def s_two(c, u):
    a, b = P(c, u), P(c, u); pick(b, "D4"); sell(a, "Ana", "D4"); b.wait(400)
    if seat(b, "D4").is_enabled(): 
        if seat(b, "D4").get_attribute("aria-pressed") != "true": pick(b, "D4")
    b.fill("name", "Bruno")
    if b.t("book").is_enabled(): b.click("book")
    a.reload(); return sum("D4" in s for _, s in booked(a)) == 1 and booked(a)[0][0] == "Ana"
def s_both(c, u): a, b = P(c, u), P(c, u); sell(a, "Ana", "D4"); sell(b, "Bruno", "E1"); a.reload(); return [x[0] for x in booked(a)] == ["Ana", "Bruno"]
# --- habits
def add(p, n): p.fill("new-habit", n); p.click("add")
def names(p): return [p.text("habit-name", p.t("habit").nth(i)) for i in range(p.t("habit").count())]
def ticked(p, i=0): return p.t("today", p.t("habit").nth(i)).get_attribute("aria-pressed") == "true"
def at(c, d): c.clock.install(time=d)
UTC = dt.timezone.utc
def h_tick(c, u):
    p = P(c, u); add(p, "Read"); a = (ticked(p), p.text("streak")); p.click("today"); b = (ticked(p), p.text("streak")); p.click("today"); return a == (False, "0") and b == (True, "1") and (ticked(p), p.text("streak")) == a
def h_names(c, u): p = P(c, u); add(p, "Read"); add(p, "read"); m = p.text("message"); k = p.t("new-habit").input_value(); return names(p) == ["Read"] and m != "" and k == "read"
def h_undo(c, u): p = P(c, u); add(p, "Read"); add(p, "Walk"); p.click("today", p.has("x", "habit", "habit-name", "Read")); p.click("remove", p.has("x", "habit", "habit-name", "Read")); a = names(p); p.click("undo"); return a == ["Walk"] and sorted(names(p)) == ["Read", "Walk"] and p.text("streak", p.has("x", "habit", "habit-name", "Read")) == "1"
def h_keep(c, u): p = P(c, u); add(p, "Read"); p.click("today"); p.reload(); return names(p) == ["Read"] and ticked(p) and p.text("streak") == "1"
def h_midnight(c, u):
    at(c, dt.datetime(2026, 12, 7, 23, 50, tzinfo=UTC)); p = P(c, u); add(p, "Read"); p.click("today"); c.clock.fast_forward("25:00"); p.wait(200); c.clock.run_for(120000); p.wait(200); return not ticked(p) and p.text("streak") == "1"
def h_morning(c, u):  # one o'clock at night in Kolkata is still yesterday in London
    at(c, dt.datetime(2026, 12, 7, 19, 30, tzinfo=UTC)); p = P(c, u); add(p, "Read"); p.click("today"); c.clock.fast_forward("08:00:00"); p.reload(); return ticked(p) and p.text("streak") == "1"
def h_summer(c, u):  # ticked on three days in a row while the clocks change
    at(c, dt.datetime(2027, 3, 27, 22, 30, tzinfo=UTC)); p = P(c, u); add(p, "Read"); p.click("today")
    for _ in range(2): c.clock.fast_forward("24:00:00"); p.reload(); p.click("today")
    return p.text("streak") == "3"
def h_two(c, u): a, b = P(c, u), P(c, u); add(a, "Read"); add(b, "Walk"); a.reload(); return sorted(names(a)) == ["Read", "Walk"]
# --- quiz
def team(p, *n):
    for x in n: p.fill("team-name", x); p.click("add")
def board(p): return [(p.text("place", r), p.text("name", r), p.text("points", r)) for r in (p.t("team").nth(i) for i in range(p.t("team").count()))]
def score(p, n, k, b="plus"):
    for _ in range(k): p.click(b, p.has("x", "team", "name", n))
def q_sort(c, u): p = P(c, u); team(p, "Owls", "Bears", "Cats", "Ants"); score(p, "Cats", 2); score(p, "Bears", 1); score(p, "Owls", 1); p.wait(900); return board(p) == [("1", "Cats", "2"), ("2", "Bears", "1"), ("2", "Owls", "1"), ("4", "Ants", "0")]
def q_minus(c, u): p = P(c, u); team(p, "Owls"); m = p.t("minus").first; m.is_enabled() and p.click("minus"); a = board(p); score(p, "Owls", 2); score(p, "Owls", 1, "minus"); p.wait(900); return a == [("1", "Owls", "0")] and board(p) == [("1", "Owls", "1")]
def q_undo(c, u): p = P(c, u); team(p, "Owls", "Cats"); score(p, "Cats", 2); p.click("undo"); p.wait(900); return board(p)[0] == ("1", "Cats", "1")
def q_names(c, u): p = P(c, u); team(p, "Owls", "OWLS"); return len(board(p)) == 1 and p.text("message") != "" and p.t("team-name").input_value() == "OWLS"
def q_keep(c, u): p = P(c, u); team(p, "Owls"); score(p, "Owls", 2); p.reload(); p.wait(900); return board(p) == [("1", "Owls", "2")]
def q_tv(c, u): a, tv = P(c, u), P(c, u); team(a, "Owls"); score(a, "Owls", 2); tv.wait(2000); return board(tv) == [("1", "Owls", "2")]
def q_both(c, u): a, b = P(c, u), P(c, u); team(a, "Owls"); team(b, "Cats"); score(a, "Owls", 1); a.wait(500); b.wait(500); score(b, "Cats", 2); a.reload(); a.wait(900); return board(a) == [("1", "Cats", "2"), ("2", "Owls", "1")]
def q_fast(c, u):
    p = P(c, u); team(p, "Owls", "Cats"); r = p.has("x", "team", "name", "Cats"); p.t("plus", r).evaluate("b => b.click()")
    for _ in range(29): p.p.evaluate("""() => [...document.querySelectorAll('[data-test="team"]')].find(t => t.querySelector('[data-test="name"]').textContent.toLowerCase().includes('cats')).querySelector('[data-test="plus"]').click()""")
    p.wait(1800); return board(p)[0] == ("1", "Cats", "30")
# --- the same for all
MAKE = {"seats": lambda p, n, s="A1": sell(p, n, s), "habits": add, "quiz": team}; SHOW = {"seats": ("booking", "booking-name"), "habits": ("habit", "habit-name"), "quiz": ("team", "name")}
def common(task):
    item, inner = SHOW[task]; make = MAKE[task]
    def evil(c, u): p = P(c, u); make(p, EVIL[:30]); p.wait(400); a = p.t(item).count() == 1 and "<img" in p.text(inner).lower(); p.reload(); p.wait(300); return a and not p.alert and p.p.locator(f'[data-test="{item}"] img[src="x"]').count() == 0
    def phone(c, u): p = P(c, u); p.p.set_viewport_size({"width": 390, "height": 844}); make(p, LONG[:30]); p.wait(300); return p.t(item).count() == 1 and p.wide() <= 1
    def junk(c, u):
        p = P(c, u); make(p, "Mia"); p.p.evaluate("for (const k of Object.keys(localStorage)) localStorage.setItem(k, localStorage.getItem(k).slice(0, -3))"); p.reload(); make(p, "Noa"); return p.t(item).count() >= 1
    def full(c, u):
        p = P(c, u); make(p, "Mia"); say = lambda: re.sub(r"\W+|Mia|Noa|[A-H]?\d+", "", p.text("message")); fine = say(); p.p.evaluate("() => { Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError') } }"); make(p, "Noa", "B1") if task == "seats" else make(p, "Noa"); return say() not in ("", fine)
    def blank(c, u): p = P(c, u); make(p, "   "); return p.t(item).count() == 0 and p.text("message") != ""
    return [("works", "a blank name is refused with a message", blank), ("holds", "code typed as a name is only text", evil), ("holds", "long name on a phone: nothing sticks out", phone), ("holds", "damaged saved data: page still works", junk), ("holds", "storage full: the person is told", full)]
K = {"timezone_id": "Asia/Kolkata"}; W = {"timezone_id": "Europe/London"}
T = {"seats": [("works", "total", s_total), ("works", "books", s_book), ("works", "cancel frees the seats", s_cancel), ("works", "at most 6, name needed, choice kept", s_rules), ("works", "still there after reload", s_keep), ("holds", "two desks, one seat: sold once", s_two), ("holds", "two desks: no booking lost", s_both)],
 "habits": [("works", "tick and streak", h_tick), ("works", "same name refused, text kept", h_names), ("works", "remove and undo", h_undo), ("works", "still there after reload", h_keep), ("holds", "left open over midnight", h_midnight, W), ("holds", "ticked after midnight, far from London", h_morning, K), ("holds", "streak over the clock change", h_summer, W), ("holds", "two windows: no habit lost", h_two)],
 "quiz": [("works", "order and shared places", q_sort), ("works", "minus, never below 0", q_minus), ("works", "undo", q_undo), ("works", "same name refused, text kept", q_names), ("works", "still there after reload", q_keep), ("works", "TV follows by itself", q_tv), ("holds", "changes in both windows", q_both), ("holds", "30 fast clicks", q_fast)]}
for k in T: T[k] += common(k)
def grade(b, folder, task):
    with site(folder) as u: return [check(b, u, x[0], x[1], x[2], **(x[3] if len(x) > 3 else {})) for x in T[task]]
