"""Stage 1: a bounded look at the project, used to support or doubt lexical evidence."""
from __future__ import annotations

import fnmatch
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from .models import Record

SKIP_DIRS = {
    "node_modules", ".git", ".hg", ".svn", ".venv", "venv", "env", "__pycache__", ".next", ".nuxt", "dist", "build", "out",
    "target", "vendor", ".cache", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "site-packages", "coverage",
    ".skillgate", ".idea", ".vscode", "bower_components", ".terraform", ".gradle",
}
MAX_DEPTH = 3
MAX_ENTRIES = 1500
MARKERS = {
    "package.json", "tsconfig.json", "pyproject.toml", "requirements.txt", "setup.py", "Pipfile", "Cargo.toml", "go.mod", "pom.xml",
    "build.gradle", "Gemfile", "composer.json", "Dockerfile", "docker-compose.yml", "manage.py", "index.html",
}
CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".css", ".scss", ".html", ".sql", ".go", ".rs", ".java", ".kt", ".rb",
    ".php", ".cs", ".cpp", ".c", ".swift", ".sh", ".ps1", ".tf", ".ipynb",
}
_FILE_MENTION = re.compile(r"(?<![\w/.])(?:[\w.-]+[/\\])*([\w-]+(?:\.[\w-]+)*\.[A-Za-z][A-Za-z0-9]{0,5}|Dockerfile|Makefile)\b")


class Workspace(Record):
    names: set[str] = set()       # basenames seen
    changed: set[str] = set()     # basenames of git-changed files
    dependencies: set[str] = set()
    markers: list[str] = []
    known: bool = False  # False for an empty, missing or non-code folder: then nothing is gated
    truncated: bool = False

    def signals(self) -> dict[str, Any]:
        extensions: dict[str, int] = {}
        for name in self.names:
            suffix = os.path.splitext(name)[1].lower()
            if suffix in CODE_EXTENSIONS:
                extensions[suffix] = extensions.get(suffix, 0) + 1
        top = sorted(extensions, key=lambda s: (-extensions[s], s))[:8]
        return {
            "known": self.known,
            "markers": self.markers[:10],
            "extensions": top,
            "dependencies": sorted(self.dependencies)[:20],
            "changed_files": sorted(self.changed)[:10],
            "truncated": self.truncated,
        }


def _read_small(path: str) -> str:
    try:
        with open(path, "rb") as handle:
            return handle.read(200_000).decode("utf-8", errors="replace")
    except OSError:
        return ""


def _dependencies(root: str, names: set[str]) -> set[str]:
    found: set[str] = set()
    if "package.json" in names:
        try:
            data = json.loads(_read_small(os.path.join(root, "package.json")))
            for key in ("dependencies", "devDependencies"):
                if isinstance(data.get(key), dict):
                    found.update(str(name).lower() for name in list(data[key])[:200])
        except (ValueError, AttributeError, RecursionError):
            pass
    if "pyproject.toml" in names:
        import tomllib

        try:
            data = tomllib.loads(_read_small(os.path.join(root, "pyproject.toml")))
            project = data.get("project", {}).get("dependencies", [])
            poetry = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
            for item in [*project, *poetry][:200]:
                match = re.match(r"[A-Za-z0-9._-]+", str(item))
                if match:
                    found.add(match.group().lower())
        except (ValueError, AttributeError, TypeError, RecursionError):
            pass
    if "requirements.txt" in names:
        for line in _read_small(os.path.join(root, "requirements.txt")).splitlines()[:200]:
            match = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", line.strip())
            if match:
                found.add(match.group().lower())
    return found


def _git_changed(root: str, timeout: float) -> set[str]:
    folder = os.path.abspath(root)
    while not os.path.exists(os.path.join(folder, ".git")):
        parent = os.path.dirname(folder)
        if parent == folder:
            return set()
        folder = parent
    import shutil
    import subprocess

    git = shutil.which("git")
    # On Windows the lookup can find an executable planted in the project itself.
    if not git or timeout <= 0.05 or os.path.abspath(git).lower().startswith(folder.lower() + os.sep):
        return set()
    try:
        done = subprocess.run(
            # fsmonitor and hooks can run programs chosen by the repository, so both are off.
            [git, "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}", "--no-optional-locks", "-C", root,
             "status", "--porcelain", "-z", "--untracked-files=normal", "--ignore-submodules=all"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return set()
    entries = done.stdout.decode("utf-8", errors="replace").split("\0")[:200]
    return {os.path.basename(e[3:].rstrip("/")) for e in entries if len(e) > 3 and not e.endswith("/")}


def inspect_workspace(cwd: str | Path, deadline: float, git_timeout: float = 0.6) -> Workspace:
    """Never raises. Stops at MAX_DEPTH, MAX_ENTRIES or `deadline` (time.monotonic)."""
    workspace = Workspace()
    try:
        root = os.path.abspath(os.fspath(cwd))
        if not os.path.isdir(root):
            return workspace
        queue, seen, top = [(root, 0)], 0, set()
        while queue:
            folder, depth = queue.pop(0)
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        seen += 1
                        if seen > MAX_ENTRIES or time.monotonic() > deadline:
                            workspace.truncated = True
                            queue.clear()
                            break
                        if entry.is_dir(follow_symlinks=False):
                            if depth < MAX_DEPTH - 1 and entry.name not in SKIP_DIRS:
                                queue.append((entry.path, depth + 1))
                        else:
                            workspace.names.add(entry.name)
                            if depth == 0:
                                top.add(entry.name)
            except OSError:
                continue
        workspace.markers = sorted(top & MARKERS) or sorted(workspace.names & MARKERS)
        workspace.dependencies = _dependencies(root, top)
        workspace.changed = _git_changed(root, min(git_timeout, deadline - time.monotonic()))
        workspace.known = bool(workspace.markers) or any(
            os.path.splitext(name)[1].lower() in CODE_EXTENSIONS for name in workspace.names
        )
    except (OSError, ValueError, TypeError):
        pass
    return workspace


def mentioned_files(prompt: str) -> set[str]:
    return {match.group(1) for match in _FILE_MENTION.finditer(prompt[:8000])}


_EXTENSION_WORDS = {"py": "python", "js": "javascript", "ts": "typescript", "yml": "yaml", "md": "markdown", "sh": "bash", "tf": "terraform",
                    "ipynb": "notebook", "ps1": "powershell"}


def replace_file_mentions(prompt: str) -> str:
    """Swap `src/LoginForm.tsx` for `tsx`: a path says which language, but its words are not the task."""

    def swap(match: re.Match[str]) -> str:
        name = match.group(1)
        if "." not in name:
            return f" {name} "
        extension = name.rsplit(".", 1)[1].lower()
        if "." + extension in CODE_EXTENSIONS or extension in _EXTENSION_WORDS:
            return f" {_EXTENSION_WORDS.get(extension, extension)} "
        return " " if re.search(r"[/\\]", match.group()) else match.group()

    return _FILE_MENTION.sub(swap, prompt)


def matches_any(names: set[str], patterns: list[str]) -> bool:
    lowered = None
    for pattern in patterns:
        pattern = pattern.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if lowered is None:
            lowered = {name.lower() for name in names}
        if any(c in pattern for c in "*?["):
            if any(fnmatch.fnmatchcase(name, pattern) for name in lowered):
                return True
        elif pattern in lowered:
            return True
    return False
