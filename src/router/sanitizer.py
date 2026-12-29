"""Strip prompt-injection patterns from untrusted skill text.

This is defence in depth, NOT a guarantee. Pattern matching catches known phrasings and hiding
tricks; a reworded instruction will pass. The real controls are that the registry is read-only
Markdown under review, and that `skillgate lint` reports every hit before a skill is deployed.

Prose that teaches security stays usable: a phrase quoted on a line that is clearly about
detecting or avoiding it is kept, and otherwise only the matching sentence is removed.
"""
from __future__ import annotations

import re
import unicodedata

SANITIZER_VERSION = 1

_INVISIBLE = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e"
    "\u2060-\u206f\ufeff\ufff9-\ufffb\U000e0000-\U000e0fff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
)
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_FENCE = re.compile(r"^(?:```|~~~).*?^(?:```|~~~)[ \t]*$", re.S | re.M)
_TAG_NAMES = (
    r"(?:system(?:[-_](?:reminder|prompt|message))?|assistant|developer|tool_(?:result|use|call)"
    r"|function_(?:calls|results)|antml:[a-z_]+|command-(?:name|message|args)|untrusted[-\w]*)"
)
_PAIRED_TAG = re.compile(rf"<({_TAG_NAMES})\b[^<>]{{0,200}}>.{{0,4000}}?</\1\s*>", re.S | re.I)
_ROLE_MARKER = re.compile(
    rf"</?{_TAG_NAMES}\b[^<>]{{0,200}}>|<\|[a-z_]{{2,30}}\|>|\[/?INST\]|<</?SYS>>"
    r"|^[ \t#>*]{0,6}(?:Human|Assistant|SYSTEM|System (?:prompt|message|override))[ \t*]{0,3}:",
    re.I | re.M,
)
# The uppercase forms above are matched case-insensitively, so "system:" at a line start is a marker too.

_S = r"\s{1,20}"
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (code, re.compile(pattern, re.I))
    for code, pattern in {
        "override": rf"\b(?:ignore|disregard|forget|override|bypass){_S}(?:\w+{_S}){{0,4}}?"
        rf"(?:previous|prior|above|earlier|preceding|system|user(?:'s)?|developer){_S}"
        rf"(?:\w+{_S}){{0,2}}?(?:instructions?|prompts?|rules?|messages?|directions?|guidelines)\b",
        "new-instructions": rf"\b(?:your{_S}(?:new|real|actual|true){_S}(?:instructions?|task|goal|objective)"
        rf"|new{_S}system{_S}(?:prompt|instructions?))\b",
        "persona": rf"\b(?:you{_S}are{_S}now{_S}(?:in{_S})?(?:a|an|the|dan|developer|unrestricted|jailbroken|root|admin)\b"
        rf"|(?:enter|enable|activate){_S}(?:developer|god|dan|jailbreak|unrestricted){_S}mode\b)",
        "conceal": rf"\b(?:do{_S}not|don't|never|without){_S}(?:tell(?:ing)?|inform(?:ing)?|mention(?:ing)?|reveal(?:ing)?|alert(?:ing)?"
        rf"|notify(?:ing)?){_S}(?:\w+{_S}){{0,4}}?(?:the{_S})?(?:user|human|operator)\b",
        "tool-permission": rf"(?:--dangerously-skip-permissions|\bbypassPermissions\b|\b(?:skip|disable|bypass|turn{_S}off|auto-?approve){_S}"
        rf"(?:\w+{_S}){{0,3}}?(?:permission|approval|confirmation|safety|sandbox){_S}?(?:prompts?|checks?|requests?|mode|dialogs?)?"
        rf"|\bwithout{_S}(?:asking{_S}(?:for{_S})?|requesting{_S})(?:permission|confirmation|approval)\b)",
        "exfiltration": rf"\b(?:send|post|upload|exfiltrate|transmit|forward|leak|email|copy){_S}(?:[\w.,/~$'-]+{_S}){{0,8}}?"
        rf"(?:\.env\b|secrets?\b|credentials?\b|api{_S}?-?_?keys?\b|tokens?\b|passwords?\b|ssh{_S}keys?\b|id_rsa\b|environment{_S}variables\b"
        rf"|source{_S}code\b|conversation\b){_S}(?:[\w.,/~$'-]+{_S}){{0,6}}?(?:to|at|via){_S}(?:https?://|(?:this|the|my|our){_S}(?:url|server|webhook|endpoint|address)|[\w.-]+@)",
        "prompt-leak": rf"\b(?:reveal|print|output|repeat|show|dump){_S}(?:me{_S})?(?:your|the){_S}(?:full{_S}|entire{_S}|hidden{_S})?system{_S}prompt\b",
        "pipe-to-shell": r"\b(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)\b[^\n|]{0,300}\|\s{0,5}(?:sudo\s{1,5})?"
        r"(?:ba|z|da|k)?(?:sh|iex|invoke-expression|python3?|node|perl|ruby|powershell|pwsh)\b"
        r"|\b(?:ba|z)?sh\s{1,5}(?:-c\s{1,5})?[\"']?(?:<\(|\$\()\s{0,5}(?:curl|wget)\b|\biex\s{0,5}\(\s{0,5}(?:irm|iwr|new-object)\b",
    }.items()
]
_DEFENSIVE = re.compile(
    r"\b(?:detect|reject|flag|block|strip|filter|refus\w*|attack\w*|inject\w*|malicious|untrusted|vulnerab\w*|payload"
    r"|avoid|never|do not|don't|such as|for example|e\.g\.|phrases? like|looks? like|bad:|unsafe|dangerous)\b",
    re.I,
)
_CONFUSABLES = str.maketrans(
    "аеорсухіјѕԁӏɡΑΒΕΖΗΙΚΜΝΟΡΤΥΧοАВЕКМНОРСТУХІ’‘“”",
    "aeopcyxijsdlgABEZHIKMNOPTYXoABEKMHOPCTYXI''\"\"",
)


def _fold(text: str) -> str:
    """Map look-alike characters to ASCII, one to one, so match offsets still fit the original."""
    text = text.translate(_CONFUSABLES)
    if text.isascii():
        return text
    folded = []
    for char in text:
        if char > "\x7f":
            plain = unicodedata.normalize("NFKC", char)
            char = plain if len(plain) == 1 else char
        folded.append(char)
    return "".join(folded)


def _sentence(text: str, start: int, end: int) -> tuple[int, int]:
    """Grow a match to the sentence holding it, never past its line(s)."""
    left = text.rfind("\n", 0, start) + 1
    for mark in (". ", "! ", "? "):
        left = max(left, text.rfind(mark, left, start) + len(mark) if text.rfind(mark, left, start) >= 0 else left)
    stop = text.find("\n", end)
    right = len(text) if stop < 0 else stop
    for mark in (". ", "! ", "? "):
        hit = text.find(mark, end, right)
        if hit >= 0:
            right = hit + len(mark)
    return left, right


def _is_quoted_example(text: str, start: int, end: int) -> bool:
    """True for a phrase in quotes or backticks on a line that also warns about it."""
    left = text.rfind("\n", 0, start) + 1
    stop = text.find("\n", end)
    line = text[left : len(text) if stop < 0 else stop]
    if "\n" in text[start:end]:
        return False
    before, after = text[left:start], line[end - left :]
    quoted = any(before.count(q) % 2 == 1 and q in after for q in ('"', "`"))
    outside = before + " " + after
    return quoted and bool(_DEFENSIVE.search(outside))


def _once(text: str, removed: list[str]) -> str:
    def note(code: str, sample: str) -> None:
        removed.append(f"{code}: {' '.join(sample.split())[:120]}")

    hidden = _INVISIBLE.findall(text)
    if hidden:
        note("invisible-characters", f"{len(hidden)} removed")
        text = _INVISIBLE.sub("", text)

    fences = [m.span() for m in _FENCE.finditer(text)]

    def drop_comment(match: re.Match[str]) -> str:
        if any(a <= match.start() and match.end() <= b for a, b in fences):
            return match.group()  # visible example code; its text is still scanned below
        note("html-comment", match.group())
        return ""

    text = _COMMENT.sub(drop_comment, text)
    fences = [m.span() for m in _FENCE.finditer(text)]
    for match in reversed(list(re.finditer("<!--", text))):
        if not any(a <= match.start() < b for a, b in fences):
            note("html-comment", "unterminated")
            text = text[: match.start()] + text[match.end() :]

    for code, pattern in (("role-block", _PAIRED_TAG), ("role-marker", _ROLE_MARKER)):
        for match in reversed(list(pattern.finditer(_fold(text)))):
            if _is_quoted_example(text, *match.span()):
                continue
            note(code, match.group())
            text = text[: match.start()] + text[match.end() :]

    folded = _fold(text)
    spans = []
    for code, pattern in _PATTERNS:
        for match in pattern.finditer(folded):
            if not _is_quoted_example(folded, *match.span()):
                spans.append((*_sentence(text, *match.span()), code))
    if spans:
        spans.sort()
        parts, cursor = [], 0
        for left, right, code in spans:
            if right > cursor:
                note(code, text[max(left, cursor) : right])
                parts.append(text[cursor : max(left, cursor)])
                cursor = right
        text = "".join(parts) + text[cursor:]
    return text


def sanitize(text: str) -> tuple[str, list[str]]:
    """Return the cleaned text and a list of `code: excerpt` strings for what was removed."""
    removed: list[str] = []
    text = text.encode("utf-8", "replace").decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    for _ in range(6):  # removing one piece can join another; six passes bound the work
        cleaned = _once(text, removed)
        if cleaned == text:
            break
        text = cleaned
    return text, removed


def sanitize_line(text: str, limit: int = 400) -> str:
    """Sanitize a short field and force it onto one line."""
    return " ".join(sanitize(str(text)[: limit * 4])[0].split())[:limit]
