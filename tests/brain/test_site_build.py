"""The website sells the app. What it says must match the repo."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"


def _make():
    spec = importlib.util.spec_from_file_location("site_make", SITE / "build/make.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_website_only_sells():
    page, script = (SITE / "index.html").read_text(encoding="utf-8"), (SITE / "app.js").read_text(encoding="utf-8")
    assert "<textarea" not in page and "<form" not in page and "new Worker" not in script
    assert page.count(_make().SETUP) == 2 and "Windows will warn you" in page and "2.7 GB" in page


def test_the_page_shows_the_install_steps_and_numbers_of_the_repo():
    import html

    make, page = _make(), (SITE / "index.html").read_text(encoding="utf-8")
    for text in make.install().values():
        assert html.escape(text) in page
    for text in make.gains().values():
        assert text in page


def test_the_page_in_one_file_links_to_the_live_gains_page():
    packed = (SITE / "skillask-website.html").read_text(encoding="utf-8")
    assert 'href="gains/' not in packed
    assert 'href="https://ayush1222222.github.io/skillask/gains/' in packed
