"""Multi-view skill chunking and ecosystem boundary extraction.

Splits every skill into three distinct indexed views:
  - view_intent:   name, description, and positive triggers / problem statements
  - view_body:     overlapping ~180-220 word (~230-256 token) passages of the full SKILL.md body
  - view_negative: negative triggers / out-of-scope boundaries for explicit subtraction
"""
from __future__ import annotations

import re
from typing import Iterable

from .models import Skill
from .text import GENERIC, tokenize

TARGET_WORDS = 180
OVERLAP_WORDS = 48
MAX_BODY_CHUNKS = 6
_HEADING_SPLIT = re.compile(r"(?m)(?=^#{1,4}\s+)")
_REDIRECT_SPLIT = re.compile(r"(?i)[;(—–]|\.\s|,?\s+(?:use|route to|see|prefer)\s+[`\w]+-[\w-]+")
_NEG_PREFIX = re.compile(
    r"(?i)^\s*do\s+not\s+(?:route|use|trigger|select)\s*(?:here|this(?:\s+skill)?)?\s*(?:if|when|for|unless)?\b"
)
_NEGATED_CLAUSE = re.compile(r"(?i)\b(?:no|not|without|isn't|doesn't|never|lacks?)\b[^,.]*")

# General platform/ecosystem markers used purely to detect disjoint tech stacks between a prompt
# and a skill's own text/file_signals (never keyed by skill id).
ECOSYSTEM_PATTERNS: dict[str, re.Pattern[str]] = {
    "ios_native": re.compile(r"(?i)\b(?:swift|swiftui|uikit|xcode|core\s*data|cocoapods|objective-c|appkit|testflight|ios\s+app)\b"),
    "android_native": re.compile(r"(?i)\b(?:kotlin|jetpack\s+compose|viewmodel|savedstatehandle|gradle|android\s+app|android\s+studio|room\s+db|apk)\b"),
    "spreadsheet": re.compile(r"(?i)\b(?:excel|vlookup|xlookup|hlookup|pivot\s*table|spreadsheet\s+formula|google\s+sheets|xlsx|macros?|vba)\b"),
    "unity_game": re.compile(r"(?i)\b(?:unity3d|unreal\s+engine|godot|monobehaviour|shaderlab|blueprint\s+graph)\b"),
    "dotnet": re.compile(r"(?i)\b(?:c#|csharp|asp\.net|entity\s+framework|blazor|wpf|dotnet|\.net\s+core)\b"),
    "java_jvm": re.compile(r"(?i)\b(?:spring\s+boot|hibernate|maven|junit|jakarta|jpa|quarkus)\b"),
    "ruby_rails": re.compile(r"(?i)\b(?:ruby\s+on\s+rails|activerecord|rspec|bundler|rakefile)\b"),
    "php_laravel": re.compile(r"(?i)\b(?:laravel|composer\.json|eloquent|artisan|wordpress|symfony)\b"),
    "python": re.compile(r"(?i)\b(?:python|fastapi|flask|django|pytest|pandas|pydantic|sqlalchemy|alembic|asyncio|pip|pyproject\.toml)\b"),
    "js_ts_web": re.compile(r"(?i)\b(?:react|next\.?js|vue|svelte|angular|typescript|javascript|node\.?js|express|tailwind|jsx|tsx|package\.json|vite|webpack)\b"),
    "sql_db": re.compile(r"(?i)\b(?:postgres(?:ql)?|mysql|sqlite|mariadb|sql|alembic|prisma)\b"),
    "devops_cloud": re.compile(r"(?i)\b(?:docker|dockerfile|kubernetes|k8s|terraform|github\s+actions|helm|nginx|ansible)\b"),
    "shell_unix": re.compile(r"(?i)\b(?:bash|zsh|shell\s+script|crontab|systemd|deploy\.sh)\b"),
}

# Ecosystems that indicate a specific non-backend/non-web client or office platform where general
# server/data/web skills should not misfire unless the skill explicitly mentions them.
EXCLUSIVE_FOREIGN = frozenset({"ios_native", "android_native", "spreadsheet", "unity_game"})

_SIGNAL_ECOSYSTEM: dict[str, str] = {
    ".py": "python", "pyproject.toml": "python", "requirements.txt": "python",
    ".ts": "js_ts_web", ".tsx": "js_ts_web", ".js": "js_ts_web", ".jsx": "js_ts_web",
    ".vue": "js_ts_web", ".svelte": "js_ts_web", "package.json": "js_ts_web", "tsconfig.json": "js_ts_web",
    ".sql": "sql_db", "schema.prisma": "sql_db",
    "dockerfile": "devops_cloud", "docker-compose.yml": "devops_cloud", ".tf": "devops_cloud",
    ".sh": "shell_unix", ".zsh": "shell_unix",
    ".swift": "ios_native", ".kt": "android_native", ".xlsx": "spreadsheet", ".cs": "dotnet",
    ".rb": "ruby_rails", ".php": "php_laravel", ".java": "java_jvm",
}


def clean_negative_text(text: str) -> str:
    """Strip routing boilerplate and redirect clauses from a negative trigger."""
    cleaned = _NEG_PREFIX.sub(" ", text)
    cleaned = _REDIRECT_SPLIT.split(cleaned, maxsplit=1)[0]
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,;:-")
    return cleaned


def negative_terms(text: str) -> list[str]:
    """Extract content terms describing the excluded situation (ignoring negated mentions)."""
    cleaned = clean_negative_text(text)
    cleaned = _NEGATED_CLAUSE.sub(" ", cleaned)
    return list(dict.fromkeys(tokenize(cleaned)))


def chunk_body(body: str, target_words: int = TARGET_WORDS, overlap_words: int = OVERLAP_WORDS,
               max_chunks: int = MAX_BODY_CHUNKS) -> list[str]:
    """Chunk a markdown body into overlapping ~200-256 token passages.

    Tries to respect markdown headings so procedural rules stay together when short, and falls back
    to sliding word windows for long sections.
    """
    text = (body or "").strip()
    if not text:
        return []
    words = text.split()
    if len(words) <= target_words + overlap_words // 2:
        return [" ".join(words)]

    sections = [s.strip() for s in _HEADING_SPLIT.split(text) if s.strip()]
    chunks: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if current:
            chunks.append(" ".join(current))

    for section in sections:
        sec_words = section.split()
        if not sec_words:
            continue
        if len(sec_words) <= target_words:
            if current and len(current) + len(sec_words) > target_words + overlap_words // 2:
                flush()
                tail = current[-overlap_words:] if overlap_words else []
                current = tail + sec_words
            else:
                current.extend(sec_words)
            continue
        if current:
            flush()
            current = []
        stride = max(1, target_words - overlap_words)
        for start in range(0, len(sec_words), stride):
            part = sec_words[start : start + target_words]
            if part:
                chunks.append(" ".join(part))
            if start + target_words >= len(sec_words) or len(chunks) >= max_chunks:
                break
        if len(chunks) >= max_chunks:
            break
    if current and len(chunks) < max_chunks:
        flush()
    return chunks[:max_chunks]


def detect_ecosystems(text: str, file_signals: Iterable[str] = ()) -> list[str]:
    """Ecosystem tags explicitly present in text or file signals."""
    found: set[str] = set()
    for name, pattern in ECOSYSTEM_PATTERNS.items():
        if pattern.search(text):
            found.add(name)
    for sig in file_signals:
        low = sig.lower().replace("\\", "/").rsplit("/", 1)[-1]
        for suffix, eco in _SIGNAL_ECOSYSTEM.items():
            if low == suffix or low.endswith(suffix):
                found.add(eco)
    return sorted(found)


def build_intent_view(skill: Skill) -> str:
    """High-precision intent view combining skill name, description, and positive triggers."""
    triggers = "; ".join(t.strip() for t in skill.triggers_positive if t.strip())
    parts = [skill.name.strip(), skill.description.strip()]
    if triggers:
        parts.append(f"Use for: {triggers}")
    return ". ".join(p.rstrip(".") for p in parts if p)[:1800]


def build_negative_view(skill: Skill) -> list[str]:
    """Cleaned negative trigger sentences suitable for dense and cross-encoder penalty scoring."""
    out: list[str] = []
    for raw in skill.triggers_negative:
        cleaned = clean_negative_text(raw)
        if len(cleaned.split()) >= 3:
            out.append(cleaned[:300])
    return out


def build_views(skill: Skill) -> dict:
    """Construct all three views plus ecosystem metadata for a single skill."""
    intent_text = build_intent_view(skill)
    body_chunks = chunk_body(skill.body)
    neg_sentences = build_negative_view(skill)
    all_text = f"{skill.name}\n{skill.description}\n{' '.join(skill.triggers_positive)}\n{skill.body}"
    ecosystems = detect_ecosystems(all_text, skill.file_signals)
    qa_intent = bool(re.search(
        r"(?i)\b(?:q\s*&\s*a|explain\s+concepts?|answer\s+questions?|general\s+knowledge|tutor|faq|concept\s+explainer)\b",
        f"{skill.description} {' '.join(skill.triggers_positive)}",
    ))
    return {
        "view_intent": intent_text,
        "view_body": body_chunks,
        "view_negative": neg_sentences,
        "ecosystems": ecosystems,
        "allow_qa": qa_intent,
    }


def best_chunk(query_terms: Iterable[str], chunks: list[str], fallback: str = "") -> str:
    """Pick the body passage with the highest specific-term overlap with the query."""
    if not chunks:
        return fallback[:500]
    if len(chunks) == 1:
        return chunks[0][:600]
    expanded = set(tokenize(" ".join(query_terms))) | set(query_terms)
    wanted = {t for t in expanded if t not in GENERIC} or expanded
    if not wanted:
        return chunks[0][:600]
    best_text, best_score = chunks[0], -1.0
    for chunk in chunks:
        tokens = set(tokenize(chunk[:1500]))
        score = len(wanted & tokens)
        if score > best_score:
            best_score = score
            best_text = chunk
    return best_text[:600]


def ecosystem_mismatch_penalty(prompt_ecosystems: set[str], skill_ecosystems: set[str],
                               allow_foreign: bool = False) -> float:
    """Return a penalty in [0, 1] when a prompt targets an exclusive foreign ecosystem.

    General principle: if a prompt explicitly names an exclusive platform ecosystem (e.g., native
    iOS/Swift, native Android/Kotlin, Excel/spreadsheet formulas, game engines) that does not appear
    anywhere in the skill's own text or file signals, subtract a strong penalty so cross-ecosystem
    lexical overlaps (e.g., 'migration', 'state', 'duplicate') do not hijack the route.
    """
    if allow_foreign or not prompt_ecosystems:
        return 0.0
    # Overlap means the skill explicitly supports at least one ecosystem the prompt uses.
    if prompt_ecosystems & skill_ecosystems:
        return 0.0
    foreign_exclusive = prompt_ecosystems & EXCLUSIVE_FOREIGN
    if foreign_exclusive:
        return 0.70 if skill_ecosystems else 0.55
    # Non-exclusive stack mismatch (e.g., Java/Spring prompt vs Python-only skill) is softer.
    if skill_ecosystems and (prompt_ecosystems - skill_ecosystems):
        strict_prompt = prompt_ecosystems & {"dotnet", "java_jvm", "ruby_rails", "php_laravel"}
        strict_skill = skill_ecosystems & {"python", "js_ts_web", "dotnet", "java_jvm", "ruby_rails", "php_laravel"}
        if strict_prompt and strict_skill and not (strict_prompt & strict_skill):
            return 0.45
    return 0.0
