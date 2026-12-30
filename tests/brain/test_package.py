"""SkillGate without a copy of the repository, the way the pasted MCP config starts it."""

from __future__ import annotations

import base64
import json
import re
import tomllib
from pathlib import Path
from urllib.parse import unquote

from skillgate import paths

ROOT = Path(__file__).resolve().parents[2]


def test_a_package_alone_uses_the_user_folder_and_its_own_skills(tmp_path, monkeypatch):
    package = tmp_path / "site-packages" / "skillgate"
    (package / "_skills").mkdir(parents=True)
    monkeypatch.setattr(paths, "__file__", str(package / "paths.py"))
    monkeypatch.setattr(paths, "PACKED_SKILLS", package / "_skills")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "me")
    for name in ("SKILLGATE_HOME", "SKILLGATE_REGISTRY"):
        monkeypatch.delenv(name, raising=False)
    assert paths.home() == tmp_path / "me" / ".skillgate"
    assert paths.registry_dir() == package / "_skills"
    own = tmp_path / "me" / ".skillgate" / "registry" / "skills"
    own.mkdir(parents=True)
    assert paths.registry_dir() == own  # your own library wins


def test_the_repository_is_used_when_it_is_there(monkeypatch):
    for name in ("SKILLGATE_HOME", "SKILLGATE_REGISTRY"):
        monkeypatch.delenv(name, raising=False)
    assert paths.home() == ROOT and paths.registry_dir() == ROOT / "registry" / "skills"


def test_the_skills_are_packed():
    build = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert build["force-include"] == {"registry/skills": "skillgate/_skills"}


def test_every_published_config_is_the_same():
    config = json.loads((ROOT / "docs" / "mcp.json").read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    pasted = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", readme, re.S)]
    assert config in pasted
    link = re.search(r"install-mcp\?name=skillgate&config=([^)\"\s]+)", readme)
    assert link and json.loads(base64.b64decode(unquote(link[1]))) == config["mcpServers"]["skillgate"]


def test_nothing_tells_people_to_install_the_other_skillgate():
    """On PyPI the name belongs to another project. Only our own address is right."""
    files = [ROOT / "README.md", *(ROOT / "docs").glob("*.md"), *(ROOT / "docs").glob("*.json"), *(ROOT / "src").rglob("*.py"), ROOT / "site" / "index.html"]
    wrong = re.compile(r"""(?:pip install|uvx(?: --from)?|uv tool install|pipx install)\s+["']?skillgate(?!\[mcp[^\]]*\] @ https://github\.com/Ayush1222222/)""")
    assert [str(f) for f in files if wrong.search(f.read_text(encoding="utf-8"))] == []
