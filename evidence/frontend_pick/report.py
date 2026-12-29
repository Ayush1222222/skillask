"""report.py auto main|complex    automatic results per option (safe before voting: names no page)
report.py human votes.txt      blind picks, joined with the answer key"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

HERE = Path(__file__).parent
ARMS = ("simple", "large", "weak", "strong", "anthropic", "uiux", "impeccable", "taste", "hallmark", "agent")


def load(name: str):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def auto(phase: str) -> None:
    runs = [r for r in load("results_complex.json" if phase == "complex" else "results.json") if r["phase"] == phase and r["brief"] != "booking" and r["status"] != "infra"]
    pages = {tuple(k.split("/")[1:]): v for k, v in load(f"auto_{phase}.json").items() if "/booking/" not in k}
    assert not any("checker_error" in v for v in pages.values()), "checker errors: fix and rerun grade.py"
    app = phase == "complex"
    head = f"{'option':11}{'runs':>5}{'timeout':>8}{'checks/12':>10}{'uncut':>7}{'all 12':>7}"
    print(head + (f"{'clicks ok':>10}{'uncut':>7}{'perfect':>8}" if app else "") + f"{'slop':>6}{'invented':>9}{'cost $':>8}{'sec':>5}  failed checks")
    for arm in ARMS:
        mine = [r for r in runs if r["arm"] == arm]
        got = [(r, pages.get((r["brief"], str(r["rep"]), arm))) for r in mine]
        real = [g for _, g in got if g]
        late = [r["status"] != "ok" for r, _ in got]
        raw = [g["score"] if g else 0 for _, g in got]
        plan = [0 if bad else s for bad, s in zip(late, raw)]
        row = f"{arm:11}{len(mine):>5}{sum(late):>8}{mean(plan):>10.2f}{mean(raw):>7.2f}{sum(s == 12 for s in plan):>7}"
        if app:
            share = [mean(v is None for v in g["use"].values()) if g else 0 for _, g in got]
            kept = [0 if bad else s for bad, s in zip(late, share)]
            row += f"{mean(kept):>10.0%}{mean(share):>7.0%}{sum(s == 1 for s in kept):>8}"
        fails = Counter(c for g in real for c in g["fails"])
        print(row + f"{mean(len(g['slop']) for g in real):>6.1f}{sum(bool(g['invented']) for g in real):>9}{mean(r['charged_usd'] for r in mine):>8.4f}"
              f"{mean(r['wall_s'] for r in mine):>5.0f}  {dict(fails.most_common())}")
    print("status:", dict(Counter(r["status"] for r in runs)), "| slop signs:", dict(Counter(s for g in pages.values() for s in g["slop"]).most_common()))
    if app:
        print("click tests failed:", dict(Counter(t for g in pages.values() for t, why in g["use"].items() if why).most_common()))


def human(path: Path) -> None:
    key, by, plain = load("key.json"), defaultdict(dict), {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            code, score = line.split()
            _, brief, _, arm = key[code].split("/")
            by[arm][brief] = int(score) if score != "-" else None
    briefs = sorted({b for v in by.values() for b in v})
    plain = by.get("simple", {})
    print(f"{'option':11}{'mean':>5}{'scored':>7}{'4 or 5':>7}{'1':>3}{'vs simple':>10}  " + " ".join(f"{b[:8]:>8}" for b in briefs))
    order = sorted(by, key=lambda a: -mean([s for s in by[a].values() if s] or [0]))
    for arm in order:
        got = [s for s in by[arm].values() if s]
        pairs = [by[arm][b] - plain[b] for b in briefs if by[arm].get(b) and plain.get(b)]  # same project only
        cells = " ".join(f"{('none' if b not in by[arm] else by[arm][b] or '-'):>8}" for b in briefs)
        print(f"{arm:11}{mean(got or [0]):>5.2f}{len(got):>5}/{len(briefs)}{sum(s >= 4 for s in got):>7}{sum(s == 1 for s in got):>3}{mean(pairs or [0]):>+10.2f}  {cells}")
    print("none = the option made no page in time; - = not scored")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("auto", "human"))
    p.add_argument("target", help="main, complex, or the file with the pasted picks")
    a = p.parse_args()
    auto(a.target) if a.what == "auto" else human(Path(a.target))
