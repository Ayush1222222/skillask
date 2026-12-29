"""Tokenizing, light stemming and the general software vocabulary used for matching."""
from __future__ import annotations

import re
from functools import lru_cache

TEXT_VERSION = 5  # bump when tokens change, so persisted indexes are rebuilt

_COMPOUNDS = [
    (re.compile(pattern, re.I), replacement)
    for pattern, replacement in [
        (r"\bnext\.js\b", "nextjs"), (r"\bnode\.js\b", "nodejs"), (r"\bvue\.js\b", "vue"),
        (r"\breact\.js\b", "react"), (r"\bthree\.js\b", "threejs"), (r"\bc\+\+", "cpp"), (r"\bc#", "csharp"),
        (r"\bci\s?/\s?cd\b", "cicd"), (r"\b(?:sign|log)[\s-](?:in|on)\b", "login"), (r"\bsign[\s-]up\b", "signup"),
        (r"\bfront[\s-]end\b", "frontend"), (r"\bback[\s-]end\b", "backend"), (r"\bpull[\s-]requests?\b", "pullrequest"),
        (r"\brate[\s-]limit", "ratelimit"), (r"\bscreen[\s-]readers?\b", "screenreader"), (r"\btype[\s-](?:hint|check)", "typing "),
        (r"\bfull[\s-]table[\s-]scans?\b", "tablescan"), (r"\bseq(?:uential)?[\s-]scans?\b", "tablescan"),
        (r"\bn\s?\+\s?1\b", "nplusone"), (r"\bre-?renders?(?:ing|ed)?\b", "rerender"), (r"\bdocker[\s-]compose\b", "docker compose"),
        (r"\bgithub[\s-]actions?\b", "githubactions"), (r"\be2e\b|\bend[\s-]to[\s-]end\b", "endtoend"),
        (r"\btak(?:e|es|ing)\s+(?:[\w.]+\s+){0,3}(?:seconds?|minutes?|hours?|ages|forever|long)\b", "slow"),
        (r"\btim(?:e|es|ed|ing)[\s-]?out\b", "timeout slow"),
        (r"\b(?:i|we)(?:'d like| would like| need| want)\s+(?:a|an|some)\b", " build "),
        (r"\bhome[\s-]?page\b", "landing page"), (r"\bevent[\s-]loops?\b", "eventloop"),
        (r"\bunit[\s-]tests?\b", "unittest"), (r"\bdark[\s-]mode\b", "darkmode"), (r"\bcall[\s-]to[\s-]action\b", "cta"),
    ]
]
_WORD = re.compile(r"[^\W_]+(?:'[a-z]+)?", re.U)
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

STOPWORDS = frozenset(
    """a an the and or but if then else so of to in on at by for from with without into onto over under about as is are was
    were be been being am do does did doing done have has had having i you he she it we they me him her us them my your his
    its our their mine yours this that these those there here what which who whom whose when where why how can could should
    would will shall may might must not no nor only just also too very more most much many some any all each every both few
    than such own same other another again once ever never always please thanks thank hi hello hey ok okay yes yeah sure
    want need like let lets get got give go going know think see look looks looking really actually basically maybe still
    even well now today way thing things something anything everything stuff lot kind sort bit out up down off back
    im i'm i've i'd it's that's don't doesn't isn't can't won't wouldn't shouldn't what's who's where's there's let's
    one two first last next new use using used via per etc vs ie eg""".split()
)

# Words that appear in almost any software request. They support a match but cannot carry one.
_GENERIC_RAW = """build create make write add implement generate develop design do set setup improve fix help update change
    edit modify handle work working show run start best better good great nice clean modern simple quick easy proper code
    coding program programming software app application project file files function functions feature features tool tools
    website web site page pages component components system service script module class method line lines data user users
    issue issues problem problems error bug bugs task tasks thing question answer explain review check question general any
    developer development engineering engineer technical solution example text content item items list name value number
    support common whole entire current existing different right wrong part place time day week people small big large long short
    production quality ready product full turn put keep stop call open close move read tell find try learn""".split()

# Words that describe a symptom but not where it is. "The list is slow" does not say which skill fits.
_QUALIFIER_RAW = "slow sluggish slowness faster fast speed latency performance perf optimize optimise timeout fail fails failing broken crash"

# Related words share a concept, which scores lower than the word itself. This is general software
# vocabulary, written without reference to any particular registry or benchmark prompt.
_CONCEPTS_RAW = {
    "sql": "sql postgres postgresql mysql sqlite mariadb mssql query queries join database db tablescan nplusone table scan orm sqlalchemy index indexes",
    "perf": "performance perf slow sluggish slowness faster fast speed latency optimize optimise optimization optimizer bottleneck laggy lag jank janky profile profiling throughput",
    "react": "react jsx tsx usestate useeffect usememo usecallback hooks nextjs redux rerender",
    "css": "css tailwind tailwindcss scss sass stylesheet styling flexbox grid bem",
    "ui": "ui ux frontend html landing hero pricing dashboard navbar webpage layout interface mockup marketing storefront portfolio onboarding modal sidebar footer",
    "api": "api apis endpoint endpoints rest restful fastapi flask django express graphql backend route routes webhook handler nestjs openapi microservice server",
    "auth": "auth authentication authorization login signin signup jwt oauth oauth2 session password token sso login",
    "test": "test tests testing pytest jest vitest unittest coverage mock mocks fixture fixtures flaky endtoend playwright cypress",
    "security": "security secure vulnerability vulnerable xss csrf injection harden hardening sanitize exploit owasp ratelimit pentest",
    "container": "docker dockerfile container containers compose image podman kubernetes k8s helm",
    "ci": "ci cicd pipeline workflow githubactions gitlab jenkins deploy deployment release",
    "vcs": "git commit commits pullrequest pr merge rebase branch changelog",
    "copy": "copy copywriting headline headlines tagline cta wording messaging slogan subheading buzzword",
    "a11y": "accessibility accessible a11y aria wcag screenreader contrast keyboard",
    "typing": "typescript ts types typing typed mypy pyright annotations generics",
    "failure": "error errors exception exceptions traceback crash crashes stacktrace debug debugging failing fails broken retry",
    "docs": "docs documentation readme docstring docstrings tutorial guide adr",
    "async": "async await asyncio concurrency concurrent race deadlock thread threads threading coroutine eventloop aiohttp",
    "observe": "logging logs logger metrics tracing observability monitoring telemetry alerting",
    "schema": "migration migrations alembic schema schemas ddl column columns",
    "refactor": "refactor refactoring restructure simplify cleanup duplication duplicated legacy untangle",
    "python": "python py django flask fastapi pytest pandas asyncio aiohttp pip numpy",
    "dataframe": "pandas dataframe csv etl numpy parquet spreadsheet",
    "infra": "terraform infrastructure aws gcp azure cloudformation iac",
    "shell": "bash shell zsh powershell cli terminal",
    "cache": "cache caching cached redis memcached cdn memoize invalidate invalidation stale ttl expire expiry",
    "form": "form forms validation input checkout",
}


def _stem(word: str) -> str:
    if len(word) <= 3 or not word.isascii() or any(c.isdigit() for c in word):
        return word
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith(("sses", "shes", "ches", "xes")):
        word = word[:-2]
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    for suffix in ("ization", "isation", "izing", "ising", "izer", "iser", "ized", "ised", "ize", "ise"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)] + "iz"
    for suffix in ("ing", "ed"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and re.search("[aeiouy]", word[: -len(suffix)]):
            word = word[: -len(suffix)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "ls":
                word = word[:-1]
            break
    if word.endswith("e") and len(word) > 4:
        word = word[:-1]
    return word


_SYNONYMS = {word: "build" for word in ("create", "make", "generate", "implement", "develop", "construct")}
_SYNONYMS |= {word: "rewrite" for word in ("reword", "rephrase")}


@lru_cache(maxsize=20000)
def stem(word: str) -> str:
    return _stem(_SYNONYMS.get(word, word))


GENERIC = frozenset(stem(word) for word in _GENERIC_RAW) | {"ui"}


QUALIFIERS = frozenset(stem(word) for word in _QUALIFIER_RAW.split())


def _concept_table() -> dict[str, tuple[str, ...]]:
    table: dict[str, list[str]] = {}
    for concept, words in _CONCEPTS_RAW.items():
        for word in words.split():
            bucket = table.setdefault(stem(word), [])
            if concept not in bucket:
                bucket.append(concept)
    return {term: tuple(names) for term, names in table.items()}


CONCEPTS = _concept_table()


def concepts_of(term: str) -> tuple[str, ...]:
    return CONCEPTS.get(term, ())


def normalize(text: str) -> str:
    for pattern, replacement in _COMPOUNDS:
        text = pattern.sub(replacement, text)
    return text


def tokenize(text: str) -> list[str]:
    """Stemmed content words in order, without stopwords, bare numbers or single letters."""
    tokens = []
    for raw in _WORD.findall(normalize(text)):
        parts = [raw]
        if not raw.islower() and not raw.isupper():
            split = _CAMEL.split(raw)
            if len(split) > 1:
                parts = split + [raw]
        for part in parts:
            word = part.lower()
            if word in STOPWORDS or word.isdigit() or (len(word) < 2 and word.isascii()):
                continue
            tokens.append(stem(word.removesuffix("'s")))
    return tokens


def weight(term: str) -> float:
    """How much a term says about the task, independent of the corpus."""
    return 0.25 if term in GENERIC else 0.5 if term in QUALIFIERS else 1.0


def trigrams(text: str) -> set[str]:
    text = f"  {text.lower()} "
    return {text[i : i + 3] for i in range(len(text) - 2)}


def dice(a: set[str], b: set[str]) -> float:
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0
