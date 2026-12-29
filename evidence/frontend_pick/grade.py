"""Check every page of a phase: grade.py pilot|main|complex. Writes auto_<phase>.json and shots/<phase>/."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

from check import check, launch, shots

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "complex"))
import use  # noqa: E402


def in_use(b, page: Path, app: str, out: Path) -> bool:
    """A picture of the app with something in it, since an empty form says little. False if it can't be used."""
    ctx = b.new_context(viewport={"width": 1280, "height": 1600}, reduced_motion="reduce")
    p = ctx.new_page()
    p.set_default_timeout(2000)
    try:
        p.goto(page.resolve().as_uri(), wait_until="load", timeout=20000)
        a = use.App(p)
        if app == "trip":
            use.spend(a, "Cottage in Whitby", "240")
            use.spend(a, "Fish and chips", "46.50", "Ben")
            use.spend(a, "Boat trip", "54", "Chloe", ("Ben", "Chloe", "Dev"))
        elif app == "orders":
            a.el("row").nth(2).click(position={"x": 12, "y": 12})
        else:
            use.go(a, "bowl", 4)
        p.wait_for_timeout(500)
        p.evaluate("scrollTo(0, 0)")
        p.screenshot(path=str(out))
        return True
    except Exception:  # the click tests say what is wrong; the picture falls back to the opening screen
        return False
    finally:
        ctx.close()


def batch(paths: list[Path]) -> list[tuple[str, dict]]:
    out = []
    with sync_playwright() as p:
        b = launch(p)
        for page in paths:
            rel = page.parent.relative_to(HERE / "pages").as_posix()
            phase, name = rel.split("/")[:2]
            brief = HERE / "briefs" / name
            facts = json.loads((brief / "facts.json").read_text(encoding="utf-8"))
            try:
                res = check(b, page, facts, (brief / "simple.txt").read_text(encoding="utf-8"))
                shots(b, page, HERE / "shots" / rel)
                if phase == "complex":
                    res["use"] = use.use(b, page, name)
                    res["pictured_in_use"] = in_use(b, page, name, HERE / "shots" / rel / "used.png")
            except Exception as exc:  # the checker broke, which says nothing about the page
                res = {"checker_error": repr(exc)[:300]}
            out.append((rel, res))
        b.close()
    return out


if __name__ == "__main__":
    phase = sys.argv[1]
    pages = sorted((HERE / "pages" / phase).rglob("index.html"))
    n = 5
    with ProcessPoolExecutor(n) as pool:
        done = dict(x for part in pool.map(batch, [pages[i::n] for i in range(n)]) for x in part)
    (HERE / f"auto_{phase}.json").write_text(json.dumps(dict(sorted(done.items())), indent=1, ensure_ascii=False), encoding="utf-8")
    broken = [k for k, v in done.items() if "checker_error" in v]
    print(f"{len(done)} pages checked, {len(broken)} checker errors", *broken)
    sys.exit(bool(broken))
