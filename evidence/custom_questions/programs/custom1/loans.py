#!/usr/bin/env python3
"""Tool library loans.

Commands:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

Dates are YYYY-MM-DD. A loan lasts LOAN_DAYS days; after that it is late.

Files, all kept in the same folder as this script:
  tools.csv         header "tool,count", one row per tool we own
  loans.json        every loan ever made; returned loans are kept, never deleted
  loans.json.lock   exists only while a lend/return is writing

Safety:
  * Lend/return take a lock file so volunteers on different laptops do not
    overwrite each other's changes.
  * Saving writes a temporary file and then swaps it in, so loans.json is
    either the old version or the new one, never half-written.
  * If loans.json cannot be parsed, the command stops and leaves it untouched.
"""

import csv
import datetime
import json
import os
import sys
import tempfile
import time

LOAN_DAYS = 21
LOCK_TIMEOUT = 30.0  # seconds to wait for another command to finish

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_CSV = os.path.join(HERE, "tools.csv")
LOANS_JSON = os.path.join(HERE, "loans.json")
LOCK_FILE = LOANS_JSON + ".lock"

USAGE = (
    "usage:\n"
    "  python loans.py lend TOOL MEMBER DATE\n"
    "  python loans.py return TOOL MEMBER DATE\n"
    "  python loans.py who TOOL\n"
    "  python loans.py overdue DATE"
)
ARITY = {"lend": 3, "return": 3, "who": 1, "overdue": 1}



class LibraryError(Exception):
    """A request that cannot be done. The message is shown to the user."""


# ---------- small helpers ----------

def date_or_none(text):
    if not isinstance(text, str):
        return None
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def parse_date(text):
    day = date_or_none(text)
    if day is None:
        raise LibraryError(f"bad date {text!r}: use YYYY-MM-DD, e.g. 2026-03-01")
    return day


def clean_member(name):
    name = name.strip()
    if not name:
        raise LibraryError("member name is empty")
    if any(c in name for c in "\t\r\n"):
        raise LibraryError("member name must not contain tabs or line breaks")
    return name


def same(a, b):
    return a.strip().casefold() == b.strip().casefold()


# ---------- tools.csv ----------

def load_tools():
    """Return {lowercase name: (name as written in tools.csv, count)}."""
    try:
        with open(TOOLS_CSV, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
    except OSError as e:
        raise LibraryError(f"cannot read tools.csv: {e}")

    if not rows or [c.strip().lower() for c in rows[0]] != ["tool", "count"]:
        raise LibraryError("tools.csv must start with the header line: tool,count")

    tools = {}
    for line_no, row in enumerate(rows[1:], start=2):
        if not row or all(not c.strip() for c in row):
            continue
        if len(row) != 2:
            raise LibraryError(f"tools.csv line {line_no}: expected 'tool,count'")
        name, count_text = row[0].strip(), row[1].strip()
        if not name:
            raise LibraryError(f"tools.csv line {line_no}: empty tool name")
        try:
            count = int(count_text)
        except ValueError:
            raise LibraryError(f"tools.csv line {line_no}: count {count_text!r} is not a whole number")
        if count < 0:
            raise LibraryError(f"tools.csv line {line_no}: count cannot be negative")
        if name.casefold() in tools:
            raise LibraryError(f"tools.csv line {line_no}: {name!r} is listed twice")
        tools[name.casefold()] = (name, count)

    if not tools:
        raise LibraryError("tools.csv lists no tools")
    return tools


def find_tool(tools, requested):
    key = requested.strip().casefold()
    if key not in tools:
        known = ", ".join(sorted(name for name, _ in tools.values()))
        raise LibraryError(f"unknown tool {requested!r}. tools.csv lists: {known}")
    return tools[key]


# ---------- loans.json ----------

def check_record(i, rec):
    def damaged(why):
        raise LibraryError(
            f"loans.json is damaged (entry {i}: {why}). It was NOT changed. "
            "Fix or restore it by hand, then try again."
        )

    if not isinstance(rec, dict):
        damaged("not an object")
    for key in ("tool", "member", "lent"):
        if not isinstance(rec.get(key), str):
            damaged(f"missing or invalid {key!r}")
    if "returned" not in rec or (rec["returned"] is not None and date_or_none(rec["returned"]) is None):
        damaged("'returned' must be null or a YYYY-MM-DD date")
    if date_or_none(rec["lent"]) is None:
        damaged("'lent' is not a YYYY-MM-DD date")


def load_loans():
    """Return the list of loan records. A missing file means no loans yet.
    Raises LibraryError, without touching the file, if it is damaged."""
    if not os.path.exists(LOANS_JSON):
        return []
    try:
        with open(LOANS_JSON, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise LibraryError(
            f"loans.json is damaged and was NOT changed ({e}). "
            "Fix or restore it by hand, then try again."
        )
    if not isinstance(data, list):
        raise LibraryError("loans.json is damaged (top level is not a list). It was NOT changed.")
    for i, rec in enumerate(data):
        check_record(i, rec)
    return data


def save_loans(loans):
    """Write to a temporary file, then swap it in. If anything fails,
    the old loans.json is still in place."""
    fd, tmp_path = tempfile.mkstemp(dir=HERE, prefix="loans-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(loans, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, LOANS_JSON)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


class Lock:
    """Lock file so only one lend/return writes at a time, even across laptops."""

    def __enter__(self):
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise LibraryError(
                        f"another command is still writing ({LOCK_FILE} exists). "
                        "Wait a moment and retry. If nobody is using the library and "
                        "the lock file is several minutes old, delete it by hand."
                    )
                time.sleep(0.5)
        with os.fdopen(fd, "w") as f:
            f.write(f"{os.getpid()} {datetime.datetime.now().isoformat()}\n")
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass
        return False


# ---------- commands ----------

def cmd_lend(tool_arg, member_arg, date_text):
    tool, total = find_tool(load_tools(), tool_arg)
    member = clean_member(member_arg)
    day = parse_date(date_text)

    with Lock():
        loans = load_loans()
        out = [l for l in loans if l["tool"] == tool and l["returned"] is None]
        if len(out) >= total:
            holders = ", ".join(l["member"] for l in out)
            raise LibraryError(f"no {tool} free: all {total} are out ({holders})")
        loans.append({"tool": tool, "member": member, "lent": day.isoformat(), "returned": None})
        save_loans(loans)

    due = day + datetime.timedelta(days=LOAN_DAYS)
    print(f"lent {tool} to {member} on {day.isoformat()}; due back {due.isoformat()}")
    return 0


def cmd_return(tool_arg, member_arg, date_text):
    tool, _ = find_tool(load_tools(), tool_arg)
    member = clean_member(member_arg)
    day = parse_date(date_text)

    with Lock():
        loans = load_loans()
        open_loans = [
            l for l in loans
            if l["tool"] == tool and same(l["member"], member) and l["returned"] is None
        ]
        if not open_loans:
            raise LibraryError(f"{member} has no open loan of {tool}")
        loan = min(open_loans, key=lambda l: l["lent"])  # oldest open loan first
        if day < parse_date(loan["lent"]):
            raise LibraryError(
                f"return date {day.isoformat()} is before the lend date {loan['lent']}"
            )
        loan["returned"] = day.isoformat()
        save_loans(loans)

    print(f"returned {tool} from {loan['member']} on {day.isoformat()} (lent {loan['lent']})")
    return 0


def cmd_who(tool_arg):
    tool, _ = find_tool(load_tools(), tool_arg)
    loans = load_loans()
    seen = []
    for l in loans:
        if l["tool"] == tool and l["returned"] is None and l["member"] not in seen:
            seen.append(l["member"])
    for member in seen:
        print(member)
    return 0


def cmd_overdue(date_text):
    day = parse_date(date_text)
    loans = load_loans()
    for l in loans:
        lent = parse_date(l["lent"])
        if lent > day:
            continue  # not lent yet on that date
        if l["returned"] is not None and parse_date(l["returned"]) <= day:
            continue  # already back by that date
        due = lent + datetime.timedelta(days=LOAN_DAYS)
        if day > due:
            print(f"{l['tool']}\t{l['member']}\tdue {due.isoformat()}")
    return 0


def main(argv):
    if not argv:
        print(USAGE, file=sys.stderr)
        return 1
    cmd, args = argv[0], argv[1:]
    if cmd not in ARITY or len(args) != ARITY[cmd]:
        print(USAGE, file=sys.stderr)
        return 1
    try:
        if cmd == "lend":
            return cmd_lend(*args)
        if cmd == "return":
            return cmd_return(*args)
        if cmd == "who":
            return cmd_who(*args)
        return cmd_overdue(*args)
    except LibraryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: file operation failed ({e}). loans.json was not changed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
