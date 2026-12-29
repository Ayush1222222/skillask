"""Facts about data files that Claude can't see when it reads them. Checked by code, so they cost nothing."""
from __future__ import annotations

from pathlib import Path

KINDS = {".csv", ".tsv", ".txt", ".json", ".jsonl", ".log", ".xml", ".ini"}


def text_format(data: bytes) -> str:
    """The text format, or "" for plain UTF-8, which needs no mention."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "UTF-16"
    if data.startswith(b"\xef\xbb\xbf"):
        return "UTF-8 with a byte order mark"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as error:
        if error.start < len(data) - 3:  # not just a character cut off at the end of the sample
            return "not UTF-8, probably Windows-1252"
    return ""


def unusual(folder: str | Path, most: int = 200) -> list[str]:
    """One line for each data file in the folder, or one level below, that isn't plain UTF-8."""
    root, facts = Path(folder), []
    files = [p for pattern in ("*", "*/*") for p in sorted(root.glob(pattern)) if p.suffix.lower() in KINDS and not p.name.startswith(".")]
    for path in files[:most]:
        try:
            with path.open("rb") as f:
                found = text_format(f.read(65536))
        except OSError:
            continue
        if found:
            facts.append(f"{path.relative_to(root).as_posix()}: {found}")
    return facts
