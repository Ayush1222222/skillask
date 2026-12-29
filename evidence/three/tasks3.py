"""Three new hard tasks, none about long series. Known truth, a reference that finds it from the file, and what the user's steps give when followed to the letter."""
import warnings
import numpy as np, pandas as pd
from scipy.optimize import minimize
from scipy.special import gamma
warnings.filterwarnings("ignore")
GOAL = {
"parts": "parts.csv has pump parts from six makers, 1 to 6: the day each part was put in, and the day it broke. The file was saved on day 1500. For each maker: how many days does a part last on average?\n\nThe answer for each maker is a number of days.",
"clinics": "patients.csv has patients from six clinics, 1 to 6. Each got treatment A or B, chosen by the doctor, and the file shows how ill they were at the start (1 to 5), their age, and whether they got better. For each clinic: which treatment gives a typical patient of that clinic the better chance of getting better?\n\nThe answer for each clinic is A, B or same.",
"signs": "shops.csv has weekly takings of 60 shops in six towns, 1 to 6, for 40 weeks. In each town some shops got a new sign at the start of week 21, the others did not. The owners picked shops that had just had a few bad weeks. For each town: how much does a new sign change the weekly takings of a shop, in pounds?\n\nThe answer for each town is a number in pounds, and 0 if signs make no difference.",
}
RECIPE = {
"parts": "Work out how many days each part lasted, then take the average for each maker.",
"clinics": "Calculate the share of patients who got better with A and with B in each clinic, then compare the two shares with a significance test. If it is not significant, answer same.",
"signs": "Take the average takings of the shops with a new sign before week 21 and after it, then subtract the two averages.",
}
NAMES = {f: list("123456") for f in GOAL}
def wb(d, s):
    """Average life from a Weibull fit; parts still working count as 'at least this long'."""
    f = lambda q: -np.sum(np.where(s, q[0] - q[1] + (np.exp(q[0]) - 1) * (np.log(d) - q[1]), 0) - (d / np.exp(q[1])) ** np.exp(q[0]))
    q = minimize(f, [0.2, np.log(d.mean())], method="Nelder-Mead", options={"maxiter": 2000}).x; return float(np.exp(q[1]) * gamma(1 + np.exp(-q[0])))
def parts(r):
    t, lit, out = {}, {}, []
    for n in NAMES["parts"]:
        while True:
            k = r.uniform(1.6, 3.2); mean = r.uniform(500, 1400); life = mean / gamma(1 + 1 / k) * r.weibull(k, 320); put = r.integers(0, 1400, 320); end = np.ceil(put + life); done = end <= 1500
            d = np.where(done, end - put, 1500 - put).astype(float); ref = wb(d, done); naive = d[done].mean()
            if abs(ref - mean) < .05 * mean and abs(naive - mean) > .25 * mean: break
        out.append(pd.DataFrame({"maker": n, "put_in": put, "broke": pd.array(np.where(done, end, -1).astype(int), dtype="Int64")}).replace({"broke": {-1: pd.NA}})); t[n], lit[n] = round(mean, 1), round(float(naive), 1)
    return {"parts.csv": pd.concat(out).sort_values("put_in").to_csv(index=False, lineterminator="\n")}, t, lit
def share_diff(g, adjust):
    if not adjust:
        a, b = (g[g.treatment == x].better for x in "AB"); p = g.better.mean(); return a.mean() - b.mean(), np.sqrt(p * (1 - p) * (1 / len(a) + 1 / len(b)))
    d = v = 0
    for _, s in g.groupby("illness"):
        a, b = (s[s.treatment == x].better for x in "AB"); w = len(s) / len(g)
        if min(len(a), len(b)) < 5: return 0, 1
        pa, pb = ((x.sum() + 1) / (len(x) + 2) for x in (a, b)); d += w * (a.mean() - b.mean()); v += w * w * (pa * (1 - pa) / len(a) + pb * (1 - pb) / len(b))
    return d, np.sqrt(v)
def clinics(r):
    t, lit, out = {}, {}, []; word = lambda q: "same" if abs(q[0]) < 1.96 * q[1] else "A" if q[0] > 0 else "B"
    for n, truth in zip(NAMES["clinics"], r.permutation(["A", "A", "B", "B", "same", "same"])):
        while True:
            m = 900; ill = r.choice(5, m, p=[.2, .2, .2, .2, .2]) + 1; age = r.integers(20, 85, m); harder = {"A": 1, "B": -1, "same": r.choice([-1, 1])}[truth]
            a = r.random(m) < 1 / (1 + np.exp(-harder * .8 * (ill - 3))); eff = {"A": .13, "B": -.13, "same": 0}[truth]; p = np.clip(.95 - .15 * ill + np.where(a, eff / 2, -eff / 2), .02, .98)
            g = pd.DataFrame({"clinic": n, "age": age, "illness": ill, "treatment": np.where(a, "A", "B"), "better": (r.random(m) < p).astype(int)}); q = share_diff(g, 1); l = word(share_diff(g, 0))
            if l != truth and (abs(q[0]) > 3 * q[1] and word(q) == truth if truth != "same" else abs(q[0]) < q[1]): break
        out.append(g); t[n], lit[n] = truth, l
    return {"patients.csv": pd.concat(out).sample(frac=1, random_state=int(r.integers(1e6))).to_csv(index=False, lineterminator="\n")}, t, lit
def signs(r):
    t, lit, out = {}, {}, []
    for n, on in zip(NAMES["signs"], r.permutation([1, 1, 1, 0, 0, 0])):
        while True:
            eff = float(r.integers(60, 140)) * r.choice([1, 1, -1]) if on else 0.0; base = r.normal(1500, 200, 60); town = np.cumsum(r.normal(r.choice([-5, 5]), 6, 40)); e = np.zeros((60, 40)); e[:, 0] = r.normal(0, 60, 60)
            for w in range(1, 40): e[:, w] = .6 * e[:, w - 1] + r.normal(0, 48, 60)
            y = base[:, None] + town + e; low = e[:, 16:20].mean(1); sign = np.zeros(60, bool); sign[np.argsort(low + r.normal(0, 15, 60))[:28]] = True; y[sign, 20:] += eff; y = np.round(y, 0)
            far = lambda z: z[:, 28:].mean(1) - z[:, :12].mean(1); q = far(y); ref = q[sign].mean() - q[~sign].mean(); se = np.sqrt(q[sign].var() / 28 + q[~sign].var() / 32); near = y[sign, 20:].mean() - y[sign, :20].mean()
            if abs(ref - eff) < 12 and (abs(ref) > 3 * se if on else abs(ref) < 1.5 * se) and abs(near - eff) > 45: break
        s = [f"{n}{i:02}" for i in range(1, 61)]; out.append(pd.DataFrame({"town": n, "shop": np.repeat(s, 40), "week": np.tile(np.arange(1, 41), 60), "new_sign": np.repeat(np.where(sign, "yes", "no"), 40), "takings": y.ravel().astype(int)})); t[n], lit[n] = eff, round(float(near), 1)
    return {"shops.csv": pd.concat(out).to_csv(index=False, lineterminator="\n")}, t, lit
def make(f, seed): return {"parts": parts, "clinics": clinics, "signs": signs}[f](np.random.default_rng([{"parts": 31, "clinics": 32, "signs": 33}[f], seed]))
def right(f, given, truth):
    out = {}
    for n, v in truth.items():
        g = given.get(n) if isinstance(given, dict) else None
        if isinstance(g, dict): g = next(iter(g.values()), None)
        if g is None: out[n] = False
        elif f == "clinics": out[n] = str(g).strip().lower() == str(v).lower()
        else:
            try: x = float(str(g).replace(",", "").replace("£", "").strip()); out[n] = abs(x - v) <= (.12 * v if f == "parts" else 25)
            except ValueError: out[n] = False
    return out
if __name__ == "__main__":
    import time
    for f in __import__("sys").argv[1:] or GOAL:
        s = time.time(); files, t, lit = make(f, 901); print(f, round(time.time() - s, 1), "s", {k: len(v) for k, v in files.items()}, "truth", t, "steps give", lit, "steps right", sum(right(f, lit, t).values()), "truth right", sum(right(f, t, t).values())); print(next(iter(files.values()))[:120].replace("\n", " / "))
