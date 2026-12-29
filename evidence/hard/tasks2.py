"""Harder tasks: the difficulty is in the situation, not in a well-known trap. Known truth, and a reference that finds it from the files alone."""
import io, sys, warnings
from itertools import product
import numpy as np, pandas as pd
from statsmodels.api import OLS, add_constant
from statsmodels.tsa.stattools import zivot_andrews, adfuller
from tasks import noise
warnings.filterwarnings("ignore")
GOAL = {
"sensor": "readings.csv has weekly readings from six sensors, a to f, over eight years. For each one: suppose something pushes it up by 10 in a single ordinary week, once. Two years later, is most of that push still in the readings, or almost none of it?\n\nThe answer for each sensor is the word most or none.",
"leaflets": "shops.csv has six shops, 1 to 6, one row per week: what the owner spent on leaflets, the temperature, and the takings. When deciding on leaflets the owner sometimes looked at the weather, but never at the takings. For each shop: when the owner spends one pound more on leaflets in a week, how much do the takings change because of it, in total?\n\nThe answer for each shop is a number in pounds, and 0 if leaflets make no difference.",
"tills": "sales.csv has every till entry of six shops, 1 to 6, for 2026. notes.txt has the messages staff sent about the tills during the year. For each shop: what were the real sales for the year, in pounds?\n\nThe answer for each shop is a number with two decimals.",
"kiln": "jobs.csv lists the jobs six potteries, 1 to 6, could do next week, and rules.txt has the rules they work by. For each pottery: what is the highest profit it can make next week?\n\nThe answer for each pottery is a number.",
}
RECIPE = {
"sensor": "Do an ADF test, then an autocorrelation test. If a series is not stationary, use the difference method. Then answer.",
"leaflets": "Work out the correlation between leaflets and takings. If it is strong, fit a regression line and use its slope to answer.",
"tills": "Remove duplicate rows, fix what the notes mention, then add up the amounts for each shop.",
"kiln": "Sort the jobs by profit per hour, then take them from the top of the list as long as the rules allow it.",
}
NAMES = {"sensor": list("abcdef"), "leaflets": list("123456"), "tills": list("123456"), "kiln": list("123456")}
T = np.arange(420); YEAR = np.column_stack([f(2 * np.pi * k * T / 52.18) for k in (1, 2) for f in (np.sin, np.cos)])

def sensor_ref(x):
    x = pd.Series(np.where(np.asarray(x) < -900, np.nan, x)).interpolate(limit_direction="both").to_numpy(); fit = None
    for b in range(40, 381, 2):
        z = np.column_stack([np.ones(420), T, YEAR, T >= b]); e = x - z @ np.linalg.lstsq(z, x, rcond=None)[0]
        if fit is None or e @ e < fit @ fit: fit = e
    rho = np.linalg.lstsq(fit[:-1, None], fit[1:], rcond=None)[0][0]; s = x - YEAR @ np.linalg.lstsq(np.column_stack([YEAR, np.ones(420), T]), x, rcond=None)[0][:4]
    za = zivot_andrews(s, regression="ct", autolag="BIC")[1]
    return "none" if rho < .75 and za < .01 else "most" if rho > .84 and za > .05 else "unsure"
def sensor(r):
    t, lit, d = {}, {}, {"week": T + 1}
    for n, kind in zip(NAMES["sensor"], r.permutation(["jump", "jump", "both", "walk", "walkyear", "walkyear"])):
        truth = "most" if kind.startswith("walk") else "none"
        while True:
            sd = r.uniform(2, 4); x = np.cumsum(r.normal(0, sd, 420)) if truth == "most" else noise(r, 420, r.uniform(.3, .55), sd * 1.5)
            if kind in ("both", "walkyear"): x = x + YEAR[:, :2] @ r.normal(0, 1, 2) * sd * 4
            if truth == "none": x = x + (T >= r.integers(130, 290)) * r.choice([-1, 1]) * sd * r.uniform(12, 18)
            x = x + r.uniform(100, 300); x = x - min(0, x.min() - 30); off = r.choice(420, r.integers(4, 9), replace=False); x[off] = -999
            clean = pd.Series(np.where(x < -900, np.nan, x)).interpolate(limit_direction="both"); l = "none" if adfuller(clean)[1] < .05 else "most"
            if sensor_ref(x) == truth and l == "most": break
        d[n], t[n], lit[n] = np.round(x, 2), truth, l
    return {"readings.csv": pd.DataFrame(d).to_csv(index=False, lineterminator="\n")}, t, lit

def leaflets_ref(g):
    x, w, y = (g[c].to_numpy() for c in ("leaflets", "temperature", "takings")); K = 9; n = len(x); t = np.arange(n)
    z = np.column_stack([x[K - i:n - i] for i in range(K)] + [w[K:], t[K:], np.sin(2 * np.pi * t[K:] / 52.18), np.cos(2 * np.pi * t[K:] / 52.18)]); m = OLS(y[K:], add_constant(z)).fit(); c = np.eye(len(m.params))[1:K + 1].sum(0); q = m.t_test(c)
    return 0.0 if q.pvalue > .05 else float(q.effect[0])
def leaflets(r):
    t, lit, parts = {}, {}, []
    for n, on in zip(NAMES["leaflets"], r.permutation([1, 1, 1, 0, 0, 0])):
        while True:
            k = 260; tt = np.arange(k + 10); w = 11 - 7 * np.cos(2 * np.pi * (tt - 3) / 52.18) + noise(r, k + 10, .5, 2); x = np.maximum(0, 60 + r.uniform(2.5, 4) * (w - 11) + noise(r, k + 10, .4, 14)); b = round(r.uniform(1.5, 4), 1) if on else 0.0; lag = int(r.integers(2, 7))
            y = 900 + r.uniform(12, 20) * (w - 11) + r.normal(0, 22, k + 10); y[lag:] += b * (x[:-lag] - 60) * (.6 if on else 0); y[lag + 1:] += b * (x[:-lag - 1] - 60) * (.4 if on else 0)
            g = pd.DataFrame({"shop": n, "week": range(1, k + 1), "leaflets": np.round(x[10:], 2), "temperature": np.round(w[10:], 1), "takings": np.round(y[10:], 2)}); slope = np.polyfit(g.leaflets, g.takings, 1)[0]; ref = leaflets_ref(g)
            if (abs(ref - b) < .08 * b if on else ref == 0) and abs(slope - b) > max(.6, .25 * b): break
        parts.append(g); t[n], lit[n] = b, round(float(slope), 2)
    return {"shops.csv": pd.concat(parts).to_csv(index=False, lineterminator="\n")}, t, lit

DAY = pd.date_range("2026-01-02", "2026-12-30")
def say(d): return f"{d.day} {d:%B}"
def tills(r):
    rows, t, msgs = {}, {}, []
    note = lambda m, d, who, s: msgs.append((pd.Timestamp(f"2026-{m:02d}-{d:02d}"), who, s))
    for n in NAMES["tills"]:
        k = 190; g = pd.DataFrame({"shop": n, "date": np.sort(r.choice(DAY, k)), "till": r.choice(["A", "B"], k), "type": r.choice(["sale", "refund"], k, p=[.92, .08]), "amount": np.round(r.choice([4.5, 6, 7.25, 12, 18.5, 24, 39.9], k) * r.choice([1, 1, 2], k), 2)})
        twin = g[g.type == "sale"].sample(6, random_state=int(r.integers(1e6))); g = pd.concat([g, twin]).sort_values("date", kind="stable").reset_index(drop=True)  # honest repeats: two people buy the same thing
        t[n] = float(np.where(g.type == "sale", g.amount, -g.amount).sum()); g["amount"] = np.where(g.type == "sale", g.amount, -g.amount); rows[n] = g
    def span(m): a = pd.Timestamp(f"2026-{m:02d}-{int(r.integers(3, 9)):02d}"); return a, a + pd.Timedelta(days=int(r.integers(30, 50)))
    s = list(r.permutation(NAMES["tills"]))
    a, b = span(3); g = rows[s[0]]; q = (g.date >= a) & (g.date <= b) & (g.till == "B"); g.loc[q, "amount"] *= 100; late = a + pd.Timedelta(days=9)
    note(5, 2, "Priya", f"Shop {s[0]}: till B was recording pence instead of pounds from {say(late)} to {say(b)}. It's fixed now, but the old entries are still wrong."); note(9, 14, "Priya", f"About the pence problem at shop {s[0]}: I checked the engineer's sheet and it started on {say(a)}, not {say(late)}. The end date was right.")
    a, b = span(6); g = rows[s[1]]; q = (g.date >= a) & (g.date <= b); rows[s[1]] = pd.concat([g, g[q]]).sort_values("date", kind="stable"); note(8, 3, "Tom", f"Shop {s[1]}: the export ran twice for {say(a)} to {say(b)}, so every entry in those days is in the file two times. Everywhere else, if two entries look the same they really are two sales.")
    a = pd.Timestamp("2026-07-01"); g = rows[s[2]]; g.loc[(g.date < a) & (g.type == "refund"), "amount"] *= -1; note(7, 1, "Ana", f"Shop {s[2]}: until yesterday refunds went in as plus amounts. From today they go in as minus, like in the other shops.")
    g = rows[s[3]]; tr = pd.DataFrame({"shop": s[3], "date": pd.Timestamp("2026-04-20"), "till": "A", "type": "sale", "amount": np.round(r.uniform(5, 60, 9), 2)}); g = g[~((g.date == tr.date[0]) & (g.till == "A"))]; t[s[3]] = float(g.amount.sum()); rows[s[3]] = pd.concat([g, tr]).sort_values("date", kind="stable"); note(4, 22, "Tom", f"We trained two new people at shop {s[3]} on 20 April. Everything on till A that day is practice, please ignore it."); note(4, 23, "Ana", "The shop at the station was closed on Monday for the training, that's all fine.")
    g = rows[s[4]]; a, b = span(10); q = (g.date >= a) & (g.date <= b) & (g.type == "sale"); t[s[4]] = float(t[s[4]] + round(g[q].amount.sum() * .0, 2)); g.loc[q, "amount"] = np.round(g[q].amount * 1.2, 2); note(12, 1, "Priya", f"Shop {s[4]}: between {say(a)} and {say(b)} sales were typed in with 20% tax on top. We always report sales without tax. Refunds were typed in without tax as usual.")
    note(2, 11, "Tom", f"Shop {s[5]}: I think till A has been counting some sales twice since January. Will look into it."); note(2, 19, "Tom", f"Shop {s[5]}: false alarm about till A, all the sales are real."); note(6, 9, "Ana", "Reminder: the picnic is on the 20th, bring a dish."); note(10, 5, "Priya", "New price lists are up in all shops.")
    d = pd.concat([rows[n] for n in NAMES["tills"]]); d["date"] = pd.to_datetime(d["date"]).dt.strftime("%Y-%m-%d"); d["amount"] = d["amount"].map("{:.2f}".format); text = "\n\n".join(f"{m[0].day} {m[0]:%B %Y}, {m[1]}:\n{m[2]}" for m in sorted(msgs, key=lambda m: m[0])) + "\n"
    t = {n: round(v, 2) for n, v in t.items()}; raw = d.assign(amount=d.amount.astype(float)); dd = raw.drop_duplicates(); return {"sales.csv": d.to_csv(index=False, lineterminator="\n"), "notes.txt": text}, t, {n: round(float(dd[dd.shop == n].amount.sum()), 2) for n in t}

RULES = """How the potteries work

- Each pottery has a number of normal hours for the week (column normal_hours). It can work up to 6 hours more, but each of those costs 9 pounds.
- A job is done completely or not at all, and once at most.
- The kiln must be set up once for each glaze colour that is used. That takes 2 hours per colour, however many jobs use it.
- Clay is limited (column clay_limit, in kilos).
- Jobs with the same letter in the column rival need the same mould, so only one of them can be done.
- A pottery that does more than 5 jobs pays 20 pounds for a helper.
"""
def kiln_best(g, first=None):
    J = list(zip(g.hours, g.profit, g.clay, g.colour, g.rival)); N, C = int(g.normal_hours.iloc[0]), int(g.clay_limit.iloc[0]); top = 0
    for pick in ([first] if first else product((0, 1), repeat=len(J))):
        s = [j for j, p in zip(J, pick) if p]; h = sum(j[0] for j in s) + 2 * len({j[3] for j in s}); rv = [j[4] for j in s if j[4]]
        if h > N + 6 or sum(j[2] for j in s) > C or len(rv) != len(set(rv)): 
            if first: return None
            continue
        top = max(top, sum(j[1] for j in s) - 9 * max(0, h - N) - 20 * (len(s) > 5)); 
        if first: return top
    return top
def kiln(r):
    t, lit, parts = {}, {}, []
    for n in NAMES["kiln"]:
        while True:
            k = 13; h = r.integers(2, 12, k); g = pd.DataFrame({"pottery": n, "job": [f"J{i + 1}" for i in range(k)], "hours": h, "profit": np.round(h * r.uniform(9, 16, k) + 8).astype(int), "clay": r.integers(3, 20, k), "colour": r.choice(["blue", "green", "white", "red"], k), "rival": r.permutation(["M", "M", "P", "P"] + [""] * (k - 4)), "normal_hours": int(h.sum() * .4), "clay_limit": 55}); top = int(kiln_best(g)); pick = [0] * k
            for i in sorted(range(k), key=lambda i: -g.profit[i] / g.hours[i]):
                pick[i] = 1
                if kiln_best(g, pick) is None: pick[i] = 0
            l = int(kiln_best(g, pick))
            if l < top * .96: break
        parts.append(g); t[n], lit[n] = top, l
    return {"jobs.csv": pd.concat(parts).to_csv(index=False, lineterminator="\n"), "rules.txt": RULES}, t, lit

def make(f, seed): return globals()[f](np.random.default_rng([seed, sum(map(ord, f)), 77]))
def right(f, given, truth):
    out = {}
    for n, v in truth.items():
        g = given.get(n) if isinstance(given, dict) else None
        if isinstance(g, dict): g = next(iter(g.values()), None)
        if g is None: out[n] = False
        elif f == "sensor": out[n] = str(g).strip().lower() == v
        else:
            try: x = float(str(g).replace(",", "").replace("£", "").strip()); out[n] = abs(x - v) <= {"leaflets": max(.15 * v, .3), "tills": .06, "kiln": .5}[f]
            except ValueError: out[n] = False
    return out

def tills_ref(files, shop_notes):  # an independent reading of the notes, written from the text and not from the generator
    import re
    d = pd.read_csv(io.StringIO(files["sales.csv"]), dtype={"shop": str}); d["date"] = pd.to_datetime(d.date); y = lambda s: pd.to_datetime(s + " 2026", format="%d %B %Y"); x = files["notes.txt"]
    m = re.search(r"Shop (\d): till B was recording pence .*? to (\d+ \w+)\.", x); a = re.search(r"started on (\d+ \w+),", x)[1]; q = (d.shop == m[1]) & (d.till == "B") & d.date.between(y(a), y(m[2])); d.loc[q, "amount"] /= 100
    m = re.search(r"Shop (\d): the export ran twice for (\d+ \w+) to (\d+ \w+),", x); q = (d.shop == m[1]) & d.date.between(y(m[2]), y(m[3])); d.loc[q, "amount"] /= 2
    m = re.search(r"Shop (\d): until yesterday refunds", x); q = (d.shop == m[1]) & (d.type == "refund"); d.loc[q, "amount"] = -d.amount.abs()
    m = re.search(r"at shop (\d) on 20 April", x); d = d[~((d.shop == m[1]) & (d.till == "A") & (d.date == y("20 April")))]
    m = re.search(r"Shop (\d): between (\d+ \w+) and (\d+ \w+) sales were typed", x); q = (d.shop == m[1]) & d.date.between(y(m[2]), y(m[3])) & (d.type == "sale"); d.loc[q, "amount"] = (d.amount / 1.2).round(2)
    return d.groupby("shop").amount.sum().round(2).to_dict()
def prove(f, seed):
    files, t, lit = make(f, seed); assert make(f, seed)[0] == files
    d = pd.read_csv(io.StringIO(next(iter(files.values()))), dtype={"shop": str, "pottery": str}, keep_default_na=False)
    ref = {n: sensor_ref(d[n].to_numpy()) for n in t} if f == "sensor" else {n: leaflets_ref(d[d.shop == n]) for n in t} if f == "leaflets" else tills_ref(files, 0) if f == "tills" else {n: kiln_best(d[d.pottery == n]) for n in t}
    ok = all(right(f, ref, t).values()) and not any(right(f, {}, t).values()) and not any(right(f, dict.fromkeys(t), t).values()); return ok, f"{'ok ' if ok else 'BAD'} {f} {seed} | first idea to the letter: {sum(right(f, lit, t).values())} of 6 | truth {t}"
if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(5) as p: res = list(p.map(prove, *zip(*[(f, int(s)) for s in sys.argv[1:] for f in GOAL])))
    for r in res: print(r[1])
    sys.exit(not all(r[0] for r in res))
