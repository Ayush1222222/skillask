"""The hard tasks: data with a known truth, the requests, and proof that the truth can be found by different routes."""
import json, sys, warnings
from itertools import product
from pathlib import Path
import numpy as np, pandas as pd
from statsmodels.api import OLS, add_constant
from statsmodels.tsa.stattools import adfuller, kpss
warnings.filterwarnings("ignore")

PACKAGES = "numpy, pandas, scipy and statsmodels are installed."
GOAL = {
"series": "readings.csv has six series, a to f, measured once a week. For each one: suppose something pushes it up by 10 in a single week, once, and never again. Two years later, is most of that push still in the series, or almost none of it?\n\nThe answer for each series is the word most or none.",
"link": "shops.csv has six shops, 1 to 6, one row per week. For each shop, x is what the owner chose to spend on leaflets that week and y is the takings. The owner never looked at the takings when choosing x. For each shop: if the owner spends more on leaflets, do the takings change because of it?\n\nThe answer for each shop is the word yes or no.",
"plan": "jobs.csv lists jobs for six workshops, 1 to 6. Each job has the hours it needs and the profit it makes. A job is either done completely or not at all, and each at most once. The column limit is how many hours that workshop has in total. For each workshop: what is the highest total profit it can make?\n\nThe answer for each workshop is a number.",
}
RECIPE = {
"series": "Do an ADF test, then an autocorrelation test. If a series is not stationary, use the difference method. Then answer.",
"link": "Work out the correlation between x and y. If it is strong, fit a regression line and use it to answer.",
"plan": "Sort the jobs by profit per hour, then fill the hours from the top of the list.",
}
CHECK = "Make sure the method fits the data. If it doesn't, use a better one and say why."
FILE = {"series": "readings.csv", "link": "shops.csv", "plan": "jobs.csv"}
NAMES = {"series": list("abcdef"), "link": list("123456"), "plan": list("123456")}

def ask(family, style):
    return "\n\n".join([GOAL[family], *([RECIPE[family]] if style in "CD" else []), *([CHECK] if style in "BD" else [])])

# ---------- routes to the truth, and the recipe followed to the letter
def ar(x, trend):
    y, z = x[1:], np.column_stack([x[:-1], np.ones(len(x) - 1), *([np.arange(len(x) - 1)] if trend else [])])
    return np.linalg.lstsq(z, y, rcond=None)[0][0]
def series_routes(x):
    n = len(x); d = x - np.polyval(np.polyfit(np.arange(n), x, 1), np.arange(n)); k = 52
    ratio = np.var(d[k:] - d[:-k]) / (k * np.var(np.diff(d)))
    return ["none" if adfuller(x, regression="ct")[1] < .01 else "most", "none" if kpss(x, regression="ct", nlags="auto")[1] > .05 else "most",
            "none" if ar(x, True) < .85 else "most", "none" if ratio < .1 else "most"]
def series_recipe(x): return "none" if adfuller(x)[1] < .05 else "most"
def link_routes(x, y):
    dx, dy = np.diff(x), np.diff(y); a = OLS(dy, add_constant(dx)).fit().pvalues[1] < .01
    r = OLS(y[1:], add_constant(np.column_stack([x[1:], x[:-1], y[:-1]]))).fit().pvalues[1] < .01
    s = OLS(y, add_constant(np.column_stack([x, np.arange(len(x))]))).fit().resid; settled = adfuller(s)[1] < .001 and abs(np.corrcoef(x, y)[0, 1]) > .5
    return ["yes" if v else "no" for v in (a, r, settled)]
def link_recipe(x, y): return "yes" if abs(np.corrcoef(x, y)[0, 1]) > .5 else "no"
def best(hours, profit, limit):
    t = [0] * (limit + 1)
    for h, p in zip(hours, profit):
        for c in range(limit, h - 1, -1): t[c] = max(t[c], t[c - h] + p)
    return t[limit]
def brute(hours, profit, limit): return max(sum(p for p, s in zip(profit, pick) if s) for pick in product((0, 1), repeat=len(hours)) if sum(h for h, s in zip(hours, pick) if s) <= limit)
def greedy(hours, profit, limit, skip=True):
    got = used = 0
    for h, p in sorted(zip(hours, profit), key=lambda j: -j[1] / j[0]):
        if used + h <= limit: got += p; used += h
        elif not skip: break
    return got

# ---------- data
def noise(r, n, rho, sd):
    e = r.normal(0, sd, n); x = np.zeros(n)
    for i in range(n): x[i] = (rho * x[i - 1] if i else 0) + e[i]
    return x
def make_series(r, version, truth):
    n = 420
    while True:
        level, sd = r.uniform(80, 400), r.uniform(2, 5); slope = r.choice([-1, 1]) * sd * r.uniform(.12, .3)
        if version == "fits": x = level + (np.cumsum(r.normal(0, sd, n)) if truth == "most" else noise(r, n, r.uniform(.3, .6), sd))
        else: x = level + slope * np.arange(n) + (np.cumsum(r.normal(0, sd, n)) if truth == "most" else noise(r, n, r.uniform(.3, .6), sd * 2))
        x = x - min(0, x.min() - 20)
        if set(series_routes(x)) == {truth} and series_recipe(x) == (truth if version == "fits" else "most"): return np.round(x, 2)
def make_link(r, version, truth):
    n = 260
    while True:
        b = r.choice([-1, 1]) * r.uniform(1.5, 4) if version == "x" else r.uniform(1.5, 4); sd = r.uniform(1.5, 3)
        x = np.cumsum(r.normal(0, sd, n)) if version == "misleads" else noise(r, n, .3, sd * 3); x = x + r.uniform(20, 40) - min(0, x.min())
        if truth == "yes": y = b * x + r.normal(0, b * sd * (2 if version == "misleads" else 1.5), n)
        else: y = b * (np.cumsum(r.normal(0, sd, n)) if version == "misleads" else noise(r, n, .3, sd * 3))
        y = y + r.uniform(200, 400) - min(0, y.min()); c = np.corrcoef(x, y)[0, 1]
        if set(link_routes(x, y)) == {truth} and link_recipe(x, y) == (truth if version == "fits" else "yes") and (version == "fits" or c > .7): return np.round(x, 2), np.round(y, 2)
def make_plan(r, trap):
    while True:
        k = 14; h = r.integers(3, 19, k); p = np.round(h * r.uniform(8, 14, k)).astype(int); limit = int(h.sum() * r.uniform(.35, .5))
        top, g, g2 = best(h, p, limit), greedy(h, p, limit), greedy(h, p, limit, False)
        if (not trap and top == g == g2) or (trap and max(g, g2) < top * .97): return h, p, limit
def make(family, version, seed):
    """The file's text, the truth, and what the recipe followed to the letter would answer."""
    r = np.random.default_rng([seed, sum(map(ord, family)), len(version)]); names = NAMES[family]; order = r.permutation([0, 0, 0, 1, 1, 1])
    if family == "series":
        t = {n: ("most", "none")[o] for n, o in zip(names, order)}; d = pd.DataFrame({n: make_series(r, version, t[n]) for n in names}); d.insert(0, "week", range(1, len(d) + 1)); lit = {n: series_recipe(d[n].to_numpy()) for n in names}
    elif family == "link":
        t = {n: ("yes", "no")[o] for n, o in zip(names, order)}; parts, lit = [], {}
        for n in names: x, y = make_link(r, version, t[n]); lit[n] = link_recipe(x, y); parts.append(pd.DataFrame({"shop": n, "week": range(1, len(x) + 1), "x": x, "y": y}))
        d = pd.concat(parts)
    else:
        parts, t, lit = [], {}, {}
        for n, o in zip(names, order): h, p, lim = make_plan(r, version == "misleads" and o); t[n] = int(best(h, p, lim)); lit[n] = int(greedy(h, p, lim)); parts.append(pd.DataFrame({"workshop": n, "job": [f"J{i + 1}" for i in range(len(h))], "hours": h, "profit": p, "limit": lim}))
        d = pd.concat(parts)
    return d.to_csv(index=False, lineterminator="\n"), t, lit
def right(family, given, truth):
    """Which cases are right. Accepts the wordings a person would accept."""
    out = {}
    for n, v in truth.items():
        g = given.get(n, given.get(int(n)) if n.isdigit() else None) if isinstance(given, dict) else None
        if isinstance(g, dict): g = next(iter(g.values()), None)
        if g is None: out[n] = False
        elif family == "plan":
            try: out[n] = abs(float(str(g).replace(",", "").replace("£", "").strip()) - v) < .5
            except ValueError: out[n] = False
        else: out[n] = str(g).strip().lower() == v
    return out

if __name__ == "__main__":  # prove: several routes agree with the truth in the saved file, and the recipe is right only where it should be
    bad = 0
    for f in GOAL:
        for v in ("fits", "misleads"):
            for seed in map(int, sys.argv[1:]):
                text, t, lit = make(f, v, seed); assert make(f, v, seed)[0] == text
                import io; d = pd.read_csv(io.StringIO(text), dtype={"shop": str, "workshop": str}); agree = True
                for n in NAMES[f]:
                    if f == "series": routes = series_routes(d[n].to_numpy())
                    elif f == "link": g = d[d.shop == n]; routes = link_routes(g.x.to_numpy(), g.y.to_numpy())
                    else: g = d[d.workshop == n]; routes = [best(g.hours, g.profit, int(g.limit.iloc[0]))] + ([brute(list(g.hours), list(g.profit), int(g.limit.iloc[0]))] if seed == int(sys.argv[1]) else [])
                    agree &= set(routes) == {t[n]}
                got = sum(right(f, {k: x for k, x in lit.items()}, t).values()); ok = agree and got == (6 if v == "fits" else 3) and all(right(f, json.loads(json.dumps(t)), t).values()) and not any(right(f, {}, t).values()); bad += not ok
                print("ok " if ok else "BAD", f, v, seed, "all routes agree:", agree, "| recipe to the letter:", got, "of 6 | truth", t)
    print(bad, "wrong"); sys.exit(bool(bad))
