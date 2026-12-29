"""Stage 2: turn a prompt and candidate skills into absolute evidence scores.

BM25 only picks and orders candidates, because its scale depends on the corpus. Whether a skill is
selected depends on `evidence`, which looks at the prompt and that one skill, so the same threshold
means the same thing with 30 skills or 100,000 and a weak best hit stays weak.
"""
from __future__ import annotations

import math
import re

from .index import Index
from .models import Record
from .text import GENERIC, QUALIFIERS, concepts_of, dice, stem, tokenize, trigrams, weight
from .workspace import Workspace, matches_any, mentioned_files, replace_file_mentions

CONCEPT_MATCH = 0.6
SECOND_SKILL_MARGIN = 0.10
THIN_SHARE = 0.2  # one matching word must be at least this share of what the prompt is about
CREATION = frozenset(stem(w) for w in ("build", "write", "design", "add", "draft", "scaffold", "prototype", "bootstrap"))
UBIQUITOUS = {"*.md", "*.txt", "readme.md", "*"}  # in nearly every project, so their presence says nothing
MAX_PROMPT = 6000
MAX_TERMS = 60

_FENCED = re.compile(r"```.*?(?:```|\Z)", re.S)
_URL = re.compile(r"https?://\S+")
_NEGATED = re.compile(
    r"(?i)\b(?:without(?:\s+using)?|instead\s+of|rather\s+than|(?:do\s+not|don't|dont|never)\s+(?:use|using|touch|change|modify|add|include|need|want))"
    r"\s+(?:(?:any|the|a|an|my|our)\s+)?[\w.+#-]+(?:\s+(?:or|and)\s+[\w.+#-]+)?"
)
_QUESTION = re.compile(r"(?i)^\W*(?:what(?:'s| is| are| does| was| were)?|who(?:'s)?|whose|when|where|which|why|is|are|was|were|does|did|explain|define|tell me|how (?:many|much|old|far|do people|does|did))\b")
_PRAISE = re.compile(
    r"(?i)^\W*(?:(?:ok|okay|great|cool|perfect|awesome|wow)\s+)?(?:many\s+)?(?:thanks|thank you|thx|cheers|lgtm|well done|(?:good|great|nice|awesome|excellent|amazing|fantastic)\s+(?:job|work|one|stuff))\b"
    r"|\b(?:looks|works|worked|is|was|are|were)\s+(?:\w+\s+){0,2}?(?:great|perfect|perfectly|good|fine|awesome|excellent|amazing)(?:\s+now)?\W*$"
)
_FOLLOW_UP = re.compile(r"(?i)\b(?:please|can you|could you|now\s+\w+|but|next|then|also|and|if|so that|until)\b")
_OWN_WORK = re.compile(r"(?i)\b(?:my|our|this|these|the following|we|i'm|i am)\b|```")
_LANGUAGE_OF = {
    # Prompt words that name a stack outright, with file types that belong to it.
    "react": ("*.tsx", "*.jsx", "package.json"), "nextj": ("*.tsx", "package.json"), "nextjs": ("*.tsx", "package.json"),
    "vue": ("*.vue", "package.json"), "typescript": ("*.ts", "*.tsx", "tsconfig.json"), "javascript": ("*.js", "package.json"),
    "node": ("*.js", "package.json"), "nodejs": ("*.js", "package.json"), "python": ("*.py", "pyproject.toml"),
    "fastapi": ("*.py", "pyproject.toml", "requirements.txt"), "django": ("*.py", "pyproject.toml"), "flask": ("*.py", "pyproject.toml"),
    "pytest": ("*.py", "pyproject.toml"), "html": ("*.html", "*.css"), "css": ("*.css", "*.html"), "tailwind": ("*.css", "*.html", "*.tsx"),
    "sql": ("*.sql",), "postgr": ("*.sql",), "postgres": ("*.sql",), "mysql": ("*.sql",), "docker": ("Dockerfile", "docker-compose.yml"),
    "dockerfil": ("Dockerfile",), "terraform": ("*.tf",), "kubernet": ("*.yaml", "*.yml"), "bash": ("*.sh",), "powershell": ("*.ps1",),
}


class Query(Record):
    terms: list[str]                    # unique, prompt order
    corrected: dict[str, str] = {}
    question: bool = False              # asks for a fact, not for work on something
    files: set[str] = set()
    stack_files: list[str] = []
    text: str = ""

    @property
    def specific(self) -> list[str]:
        return [t for t in self.terms if t not in GENERIC]


class Scored(Record):
    id: str
    score: float              # after penalties; compared with the threshold
    order: float              # score plus small workspace and BM25 tie-breaks
    matched: set[str]
    tokens: int
    features: dict
    notes: list[str]


def _without_praise(text: str) -> str:
    """Drop clauses that only thank or praise. "Good job on the nightly run" names work already done."""
    clauses = re.split(r"([,;!\n]|\.\s)", text)
    return "".join(" " if _PRAISE.search(c) and not _FOLLOW_UP.search(c) else c for c in clauses)


def analyze(prompt: str) -> Query:
    if len(prompt) > MAX_PROMPT:
        prompt = prompt[: MAX_PROMPT - 1500] + "\n" + prompt[-1500:]
    prose = _URL.sub(" ", prompt)
    without_code = _FENCED.sub(" ", prose)
    if len(tokenize(without_code)) >= 3:
        prose = without_code
    files = mentioned_files(prose)
    prose = _without_praise(prose)
    prose = replace_file_mentions(_NEGATED.sub(" ", prose))
    terms = list(dict.fromkeys(tokenize(prose)))[:MAX_TERMS]
    stack = [pattern for term in terms for pattern in _LANGUAGE_OF.get(term, ())]
    question = bool(_QUESTION.match(prompt)) and not _OWN_WORK.search(prompt) and not files
    return Query(terms=terms, question=question, files=files, stack_files=stack, text=prose)


def _close(a: str, b: str) -> bool:
    """True when the words are one edit apart. Two would turn real words into others (internal, interface)."""
    allowed = 1
    if abs(len(a) - len(b)) > allowed:
        return False
    before2: list[int] = []
    before = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            cost = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before2[j - 2] + 1)
            row.append(cost)
        if min(row) > allowed:
            return False
        before2, before = before, row
    return before[-1] <= allowed


def correct_spelling(query: Query, index: Index) -> None:
    """Replace words the registry has never seen with a one-typo neighbour that it has."""
    unknown = [t for t in query.specific if len(t) >= 5 and t.isascii() and t.isalpha() and not concepts_of(t)]
    known = index.document_frequency(unknown)
    for term in [t for t in unknown if t not in known][:8]:
        near = [w for w in index.vocabulary_near(term[:2]) if len(w) >= 5 and w not in GENERIC and _close(term, w)]
        if near:
            best = max(near, key=lambda w: (dice(trigrams(term), trigrams(w)), w))
            query.corrected[best] = term
            query.terms[query.terms.index(term)] = best


def _best(term: str, others: set[str], concepts: set[str]) -> float:
    if term in others:
        return 1.0
    return CONCEPT_MATCH if any(c in concepts for c in concepts_of(term)) else 0.0


def _concepts(terms) -> set[str]:
    return {c for t in terms if t not in GENERIC for c in concepts_of(t)}


def phrase_evidence(query: Query, phrase: list[str], exact: bool = False) -> float:
    """0 to 1: how fully the prompt covers one trigger phrase, scaled by how much was matched.

    Both directions count and the smaller one is used, so a single prompt word cannot match a
    whole phrase through a shared concept, and a long prompt cannot match by sheer length.
    """
    phrase_set, prompt_set = set(phrase), set(query.terms)
    phrase_concepts, prompt_concepts = (set(), set()) if exact else (_concepts(phrase), _concepts(query.terms))
    from_prompt = sum(weight(t) * _best(t, phrase_set, phrase_concepts) for t in query.terms)
    if not from_prompt:
        return 0.0
    from_phrase = sum(weight(t) * _best(t, prompt_set, prompt_concepts) for t in phrase)
    mass = min(from_prompt, from_phrase)
    coverage = from_phrase / sum(weight(t) for t in phrase)
    return math.sqrt(coverage) * (1 - math.exp(-mass))


def score_skill(query: Query, skill_id: str, data: dict, tokens: int, workspace: Workspace,
                semantic: float = 0.0) -> Scored:
    notes: list[str] = []
    tie_break = 0.0
    triggers = data["triggers"]
    best_phrase, best = [], 0.0
    for phrase in triggers:
        value = phrase_evidence(query, phrase)
        if value > best:
            best, best_phrase = value, phrase
    own = {t for phrase in triggers for t in phrase}
    vocabulary = own | set(data["extra"])
    matched = {t for t in query.specific if t in vocabulary or set(concepts_of(t)) & _concepts(own)}
    # Breadth: how much of the prompt the whole skill explains, not just one phrase.
    explained = sum(weight(t) * _best(t, own, _concepts(own)) for t in query.specific)
    explained += 0.5 * sum(weight(t) for t in query.specific if t in data["extra"])
    share = min(1.0, explained / max(1.0, min(4.0, sum(weight(t) for t in query.specific))))
    union = (1 - math.exp(-explained / 1.5)) * (0.5 + 0.5 * share)
    evidence = 0.68 * best + 0.32 * union
    if best_phrase and evidence > 0.2:
        evidence += 0.05 * dice(trigrams(" ".join(query.terms[:12])), trigrams(" ".join(best_phrase)))
    if semantic > 0:
        evidence += 0.35 * semantic * (1 - evidence)
        notes.append(f"semantic {semantic:.2f}")

    # Files support evidence that already exists. They never create it.
    signals = data["signals"]
    if signals and evidence > 0.2:
        if matches_any(query.files, signals):
            evidence += 0.10
            notes.append("file named in prompt")
        elif not (telling := [s for s in signals if s.lower() not in UBIQUITOUS]):
            pass
        elif workspace.known and matches_any(workspace.names, telling):
            evidence += 0.03
            if matches_any(workspace.changed, telling):
                evidence += 0.03
            notes.append("workspace match")
        elif workspace.known and not workspace.truncated and not (set(query.stack_files) & set(signals)):
            # People add new kinds of files to existing projects, so a missing file type says little.
            # It breaks ties, and lowers the score only when the prompt neither asks for something
            # new nor names more than one specific thing.
            if len(matched - QUALIFIERS) < 2 and not CREATION & set(query.terms):
                evidence *= 0.8
                notes.append("weak match, workspace mismatch")
            else:
                tie_break = -0.03

    # Only the words themselves count against a skill: a merely related topic is not an exclusion.
    against = max((phrase_evidence(query, phrase, exact=True) for phrase in data["negatives"]), default=0.0)
    if against > 0.25:
        evidence *= 1 - 0.55 * against
        notes.append(f"negative trigger {against:.2f}")
    if data["generic"] > 0.35:
        evidence *= 1 - 0.45 * data["generic"]
        notes.append("generic skill")
    if query.question:
        evidence *= 0.7
        notes.append("general question")
    evidence = min(evidence, 1.0)
    return Scored(id=skill_id, score=evidence, order=evidence + tie_break, matched=matched, tokens=tokens, features=data, notes=notes)


def rank(query: Query, index: Index, workspace: Workspace, semantic: dict[int, float] | None = None,
         lexical: list[tuple[int, float]] | None = None) -> list[Scored]:
    """All plausible candidates, best first."""
    hits = dict(index.search(query.terms) if lexical is None else lexical)
    for row in semantic or {}:
        hits.setdefault(row, 0.0)
    if not hits:
        return []
    top = max(hits.values()) or 1.0
    scored = []
    for row, (skill_id, data, tokens) in index.feature_rows(list(hits)).items():
        item = score_skill(query, skill_id, data, tokens, workspace, (semantic or {}).get(row, 0.0))
        item.order += 0.04 * hits[row] / top
        scored.append(item)
    scored.sort(key=lambda s: (-s.order, s.id))
    return scored


def _residual(query: Query, skill: Scored, other: Scored) -> float:
    """Evidence for `skill` once the words that `other` accounts for are taken away."""
    rest = Query(terms=[t for t in query.terms if t not in other.matched], question=query.question)
    return score_skill(rest, skill.id, skill.features, skill.tokens, Workspace()).score


def _thin(query: Query, skill: Scored) -> bool:
    """True when a single passing word is all that links a longer prompt to the skill."""
    if any(note.startswith(("semantic", "file named")) for note in skill.notes):
        return False
    return len(skill.matched - QUALIFIERS) <= 1 and len(query.specific) * THIN_SHARE > 1


def decide(query: Query, ranked: list[Scored], threshold: float) -> tuple[list[str], float, str]:
    """(selected ids, confidence, reason). Selecting nothing is a normal answer."""
    if not ranked:
        return [], 0.0, "no skill shares any specific vocabulary with the prompt"
    top = ranked[0]
    confidence = round(top.score, 3)
    detail = f" ({', '.join(top.notes)})" if top.notes else ""
    if top.score < threshold:
        return [], confidence, f"best candidate {top.id} is below the threshold {threshold:.2f}{detail}"
    if _thin(query, top):
        return [], confidence, f"only one word links {top.id} to a longer prompt{detail}"
    rival = ranked[1] if len(ranked) > 1 else None
    if rival and top.order - rival.order < 0.015 and top.score < threshold + 0.05:
        return [], confidence, f"weak evidence split between {top.id} and {rival.id}"
    selected = [top.id]
    reason = f"{top.id} matches on {', '.join(sorted(top.matched)[:6]) or 'meaning'}{detail}"
    # A second skill must earn its place on the part of the prompt the first one does not explain,
    # and the first must still stand without the second's part. Two views of one job fail this.
    for other in ranked[1:4]:
        if other.features["generic"] >= 0.35 or other.score < threshold + SECOND_SKILL_MARGIN or _thin(query, other):
            continue
        if _residual(query, other, top) >= threshold + SECOND_SKILL_MARGIN and _residual(query, top, other) >= threshold:
            selected.append(other.id)
            reason += f"; {other.id} covers {', '.join(sorted(other.matched - top.matched)[:4])}"
            break
    return selected, confidence, reason
