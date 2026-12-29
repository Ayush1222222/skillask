"""Router settings from the environment and `<SKILLGATE_HOME>/.env` (the real environment wins)."""
from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from skillgate import paths

from .models import Record

DEFAULT_THRESHOLD = 0.42
MAX_RERANK_TIMEOUT = 3.0
EMBEDDING_PROVIDERS = ("off", "local", "sentence-transformers", "openai", "gemini")
RERANKERS = ("off", "local", "anthropic", "gemini", "ollama")


def parse_env_file(path: Path) -> dict[str, str]:
    """Read KEY=VALUE lines. Supports `export`, quotes and trailing comments; no expansion."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return {}
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if value[:1] in ("'", '"') and value.find(value[0], 1) > 0:
            value = value[1 : value.find(value[0], 1)]
        elif value.startswith("#"):
            value = ""
        else:
            value = value.split(" #", 1)[0].rstrip()
        if key.isidentifier():
            values[key] = value
    return values


def _number(value: str | None, default: float, low: float, high: float) -> float:
    try:
        number = float(value) if value else default
    except ValueError:
        return default
    return min(max(number, low), high) if number == number else default


def _choice(value: str | None, allowed: tuple[str, ...]) -> str:
    value = (value or "off").strip().lower()
    return value if value in allowed else "off"


class RouterConfig(Record):
    home: Path
    registry_dir: Path
    log_dir: Path
    cache_dir: Path
    embeddings: str = "off"
    reranker: str = "off"
    rerank_model: str = ""
    rerank_timeout: float = MAX_RERANK_TIMEOUT
    threshold: float = DEFAULT_THRESHOLD
    log_prompts: bool = False
    total_budget: float = 4.5  # seconds for a whole route() call; the contract allows 5
    keys: dict[str, str] = {}  # secrets: kept out of logs and out of repr()

    def __repr__(self) -> str:
        shown = {k: v for k, v in vars(self).items() if k != "keys"}
        return f"RouterConfig({shown}, keys={sorted(self.keys)})"

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "RouterConfig":
        real = dict(os.environ if environ is None else environ)
        home = Path(real.get("SKILLGATE_HOME") or paths.default_home())
        env = {**parse_env_file(home / ".env"), **{k: v for k, v in real.items() if v}}

        def folder(name: str, default: Path) -> Path:
            return Path(env[name]).expanduser() if env.get(name) else default

        return cls(
            home=home,
            registry_dir=folder("SKILLGATE_REGISTRY", paths.default_registry(home)),
            log_dir=folder("SKILLGATE_LOG_DIR", home / "logs"),
            cache_dir=folder("SKILLGATE_CACHE_DIR", home / ".skillgate" / "cache"),
            embeddings=_choice(env.get("SKILLGATE_EMBEDDINGS"), EMBEDDING_PROVIDERS),
            reranker=_choice(env.get("SKILLGATE_RERANKER"), RERANKERS),
            rerank_model=env.get("SKILLGATE_RERANK_MODEL", ""),
            rerank_timeout=_number(env.get("SKILLGATE_RERANK_TIMEOUT"), MAX_RERANK_TIMEOUT, 0.05, MAX_RERANK_TIMEOUT),
            threshold=_number(env.get("SKILLGATE_THRESHOLD"), DEFAULT_THRESHOLD, 0.05, 1.0),
            log_prompts=env.get("SKILLGATE_LOG_PROMPTS") == "1",
            keys={
                name: env[name]
                for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "OLLAMA_HOST")
                if env.get(name)
            },
        )
