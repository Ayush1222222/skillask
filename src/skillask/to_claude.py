"""Opens Claude with a message filled in. Claude never sends it by itself: the person reads it and presses Enter.

The links are documented at claude.com/docs/desktop/deep-links and code.claude.com/docs/en/deep-links."""

from __future__ import annotations

import sys
from urllib.parse import quote

# Where a message can go, best first: the scheme, its link, the most characters it fills in.
PLACES = (("app", "claude", "claude://code/new", 14_336), ("terminal", "claude-cli", "claude-cli://open", 5_000))
MOST_LINK = 25_000  # Claude cuts a longer link at about 26 KB


def _opens(scheme: str) -> bool:
    """Does a program on this computer open links of this kind? Finds apps from the Microsoft Store too."""
    if sys.platform != "win32":
        return False
    import ctypes

    text, size = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
    is_protocol, program = 0x1000, 20
    return ctypes.WinDLL("shlwapi").AssocQueryStringW(is_protocol, program, scheme, None, text, ctypes.byref(size)) == 0


def _start(link: str) -> None:
    import os

    os.startfile(link)  # type: ignore[attr-defined]


def link(address: str, text: str, most: int) -> str:
    """The link with the whole message in it, or empty when it doesn't fit. A message is never cut."""
    if len(text.encode("utf-16-le")) // 2 > most:
        return ""
    whole = f"{address}?q={quote(text, safe='')}"
    return whole if len(whole) <= MOST_LINK else ""


def send(text: str) -> dict[str, object]:
    """`where` is "app", "terminal" or empty when Claude was not found. `filled` is False when the message is too long for a link."""
    for where, scheme, address, most in PLACES:
        if not _opens(scheme):
            continue
        full = link(address, text, most)
        try:
            _start(full or address)
        except OSError:
            continue
        return {"where": where, "filled": bool(full)}
    return {"where": "", "filled": False}
