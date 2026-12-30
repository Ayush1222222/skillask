"""The website asks the fixed questions by itself. They must be the ones the code asks."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"


def _make():
    spec = importlib.util.spec_from_file_location("site_make", SITE / "build/make.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_page_asks_the_same_questions_as_the_code():
    assert json.loads((SITE / "build/questions.json").read_text(encoding="utf-8")) == json.loads(json.dumps(_make().questions()))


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
