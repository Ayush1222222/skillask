"""`skillgate doctor`: is everything there that SkillGate needs? Each check says what to do when it isn't."""

from __future__ import annotations

import shutil
import sys

from . import brain_cli, paths, providers, web


def check_up(kind: str = "", model: str = "") -> list[tuple[bool, str, str]]:
    """(fine, what was checked, what was found or what to do). Never shows a key or an address."""
    good = sys.version_info >= (3, 11)
    results = [(good, "Python", sys.version.split()[0] + ("" if good else ", but 3.11 or newer is needed"))]
    skills = len(list(paths.registry_dir().glob("*.md")))
    results.append((skills > 0, "Skills", f"{skills} in the registry" if skills else "none found. Run SkillGate from its own folder, or set SKILLGATE_HOME"))
    try:
        results.append((True, "Catalogue", f"{len(brain_cli.catalogue())} skills to choose from"))
    except (OSError, ValueError):
        results.append((False, "Catalogue", "src/skillgate/catalogue.json can't be read"))
    pages = web.site_files(paths.home() / "site")
    results.append(("/" in pages, "Website", "found" if "/" in pages else "the site folder is missing, so skillgate serve offers only the API"))
    try:
        chosen = providers.choose(kind, model)
    except providers.BrainError as error:
        return [*results, (False, "Model", str(error))]
    if chosen.kind == "claude-code" and not shutil.which("claude"):
        return [*results, (False, "Model", "Claude Code was not found on this computer")]
    where = "runs on this computer" if chosen.local else "remote: requests leave this computer and may cost money. Not tried"
    return [*results, (True, "Model", f"{chosen.model} ({chosen.label}), {where}")]
