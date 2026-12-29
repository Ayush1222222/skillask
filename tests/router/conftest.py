"""Router fixtures: a small registry of our own, isolated folders, and no network or real .env."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from router_fixtures import SKILLS, write_skill

@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith("SKILLGATE_") or name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "OLLAMA_HOST"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SKILLGATE_HOME", str(tmp_path / "home"))
    for name, folder in (("REGISTRY", "registry"), ("LOG_DIR", "logs"), ("STATE_DIR", "state"), ("CACHE_DIR", "cache")):
        monkeypatch.setenv(f"SKILLGATE_{name}", str(tmp_path / folder))


@pytest.fixture
def registry(tmp_path) -> Path:
    for skill_id, fields in SKILLS.items():
        write_skill(tmp_path / "registry", skill_id, **fields)
    return tmp_path / "registry"


@pytest.fixture
def empty_dir(tmp_path) -> Path:
    folder = tmp_path / "fresh"
    folder.mkdir()
    return folder


@pytest.fixture
def react_dir(tmp_path) -> Path:
    folder = tmp_path / "webapp"
    (folder / "src").mkdir(parents=True)
    (folder / "package.json").write_text('{"dependencies": {"react": "19", "next": "16"}}', encoding="utf-8")
    (folder / "src" / "App.tsx").write_text("export const App = () => null\n", encoding="utf-8")
    return folder
