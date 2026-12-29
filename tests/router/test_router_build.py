"""Asking for a site, page or app to be built is one kind of task, whatever it is about."""
from pathlib import Path

import pytest

from router.config import RouterConfig
from router.engine import route
from router.intent import BUILD_SKILL, is_build_request, may_be_build_request

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("prompt", [
    "make a habit tracker web app that looks amazing", "need a site for my cousins wedding with rsvp form", "can u build a dashboard for my orders",
    "Hi. I want a landing page for a dog walker in Pune.", "create an inventory app for our shop", "website for my nonprofit, donate button", "small web app where people log climbs", "my club wants a website", "I'd like a site for my shop", "Create a bilingual (English/Spanish) site for a cafe",
    "design a catchy, modern homepage for a gym",
])
def test_build_requests(prompt):
    assert is_build_request(prompt)


@pytest.mark.parametrize("prompt", [
    "should i make a website or an app", "what does it cost to build a website", "don't build a website yet", "which skill made the landing page i liked",
    "make the landing page load faster", "build a docker image for my app", "write a test for a website", "create a website scraper in python",
    "build a landing page without the generic template look", "make this page work with a screen reader", "", "website is down again", "the dashboard for the team looks nice", "website for a shop, how much is that?", "app store rejected us", "add a page number to the site footer",
])
def test_everything_else(prompt):
    assert not is_build_request(prompt)


def test_long_text_is_fast():
    import time
    start = time.perf_counter()
    for text in ("make a " + "very " * 5000, "a " * 5000 + "website", "need " * 3000):
        is_build_request(text), may_be_build_request(text)
    assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize(("prompt", "want"), [("make a habit tracker web app", [BUILD_SKILL]), ("do u think a website is enough or do i need an app store app", []), ("which skill made the landing page i liked", [])])
def test_route(tmp_path, prompt, want):
    config = RouterConfig(home=tmp_path, registry_dir=ROOT / "registry" / "skills", log_dir=tmp_path, cache_dir=tmp_path)
    assert route(prompt, tmp_path, config=config).selected_skills == want
