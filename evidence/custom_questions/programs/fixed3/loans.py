#!/usr/bin/env python3
"""Tool library loans: lend, return, who, overdue.

Usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

Files (all kept in the same folder as this script):
  tools.csv   tool,count      - what the library owns
  loans.json  list of loans   - the record of every loan
  loans.lock  present only while a change is being written

Standard library only.
"""

import csv
import datetime
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_CSV = os.path.join(HERE, "tools.csv")
LOANS_JSON = os.path.join(HERE, "loans.json")
LOCK_FILE = os.path.join(HERE, "loans.lock")

LOAN_DAYS = 14        # assumed loan period; a loan is overdue after this many days
LOCK_TIMEOUT = 10.0   # seconds to wait for another volunteer's change to finish

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
LOAN_KEYS = {"tool", "member", "lent", "returned"}


class LibraryError(Exception):
    """A request that cannot be carried out. The message says why."""


# ---------- dates ----------

def as_date(text):
    """Return a datetime.date for a strict YYYY-MM-DD string, else None."""
    if not isinstance(text, str) or not DATE_RE.fullmatch(text):
        return None
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def require_date(text, what="date"):
    day = as_date(text)
    if day is None:
        raise LibraryError(f"{what} '{text}' is not a real date in YYYY-MM-DD form")
    return day


# ---------- tools.csv ----------

def load_tools():
    """Return {tool name: number owned}. Raises LibraryError if tools.csv is bad."""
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
            continue  # blank line
        if len(row) != 2:
            raise LibraryError(f"tools.csv line {line_no}: expected 2 columns, found {len(row)}")
        name, count = row[0].strip(), row[1].strip()
        if not name:
            raise LibraryError(f"tools.csv line {line_no}: tool name is empty")
        if not count.isdigit():
            raise LibraryError(f"tools.csv line {line_no}: count '{count}' is not a whole number")
        if name in tools:
            raise LibraryError(f"tools.csv line {line_no}: '{name}' is listed twice")
        tools[name] = int(count)
    return tools


def require_tool(tools, tool):
    if tool not in tools:
        raise LibraryError(f"'{tool}' is not in tools.csv")
    return tools[tool]


# ---------- loans.json ----------

def valid_loan(x):
    return (
        isinstance(x, dict)
        and set(x) == LOAN_KEYS
        and isinstance(x["tool"], str)
        and isinstance(x["member"], str)
        and as_date(x["lent"]) is not None
        and (x["returned"] is None or as_date(x["returned"]) is not None)
    )


def load_loans():
    """Return the list of loans. A missing file means no loans yet.

    If loans.json is damaged, raise LibraryError and touch nothing.
    """
    if not os.path.exists(LOANS_JSON):
        return []
    try:
        with open(LOANS_JSON, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise LibraryError(
            f"loans.json is damaged ({e}). It has been left exactly as it was. "
            "Repair it or restore a backup, then try again."
        )
    if not isinstance(data, list) or not all(valid_loan(x) for x in data):
        raise LibraryError(
            "loans.json has an unexpected structure. It has been left exactly as it was. "
            "Repair it or restore a backup, then try again."
        )
    return data


def save_loans(loans):
    """Write the whole list to a temp file, then swap it in.

    If the program stops part-way, loans.json is either the old version or the
    new one, never a half-written file.
    """
    tmp = LOANS_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(loans, f, indent=2, ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, LOANS_JSON)


class Lock:
    """Exclusive lock across laptops sharing the folder.

    Creating loans.lock is atomic, so only one process can hold it. The lock is
    never broken automatically. If a crash leaves it behind, the error message
    says to delete it by hand once you are sure nobody else is running.
    """

    def __enter__(self):
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                self.fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                if time.monotonic() > deadline:
                    raise LibraryError(
                        f"another change is still in progress ({LOCK_FILE} exists). "
                        "Try again in a moment. If nobody else is using loans.py, "
                        "delete that file and retry."
                    )
                time.sleep(0.2)

    def __exit__(self, exc_type, exc, tb):
        os.close(self.fd)
        try:
            os.remove(LOCK_FILE)
        except FileNotFoundError:
            pass
        return False


# ---------- commands ----------

def open_loans(loans, tool=None):
    return [
        l for l in loans
        if l["returned"] is None and (tool is None or l["tool"] == tool)
    ]


def cmd_lend(tool, member, date_text):
    tools = load_tools()
    owned = require_tool(tools, tool)
    if not member:
        raise LibraryError("member name is empty")
    require_date(date_text)

    with Lock():
        loans = load_loans()
        out = open_loans(loans, tool)
        if len(out) >= owned:
            raise LibraryError(f"no {tool} is free: all {owned} are out on loan")
        if any(l["member"] == member for l in out):
            raise LibraryError(f"{member} already has a {tool} on loan")
        loans.append({"tool": tool, "member": member, "lent": date_text, "returned": None})
        save_loans(loans)
    print(f"Lent {tool} to {member} on {date_text}.")


def cmd_return(tool, member, date_text):
    tools = load_tools()
    require_tool(tools, tool)
    day = require_date(date_text)

    with Lock():
        loans = load_loans()
        matches = [l for l in open_loans(loans, tool) if l["member"] == member]
        if not matches:
            raise LibraryError(f"{member} has no open loan of {tool}")
        loan = matches[0]
        if day < as_date(loan["lent"]):
            raise LibraryError(
                f"return date {date_text} is before the lend date {loan['lent']}"
            )
        loan["returned"] = date_text
        save_loans(loans)
    print(f"Returned {tool} from {member} on {date_text}.")


def cmd_who(tool):
    tools = load_tools()
    require_tool(tools, tool)
    with Lock():
        loans = load_loans()
    for l in open_loans(loans, tool):
        print(l["member"])


def cmd_overdue(date_text):
    day = require_date(date_text)
    with Lock():
        loans = load_loans()
    for l in open_loans(loans):
        due = as_date(l["lent"]) + datetime.timedelta(days=LOAN_DAYS)
        if day > due:
            print(f"{l['tool']}\t{l['member']}\tdue {due.isoformat()}")


USAGE = (
    "usage:\n"
    "  python loans.py lend TOOL MEMBER DATE\n"
    "  python loans.py return TOOL MEMBER DATE\n"
    "  python loans.py who TOOL\n"
    "  python loans.py overdue DATE"
)

ARITY = {"lend": 3, "return": 3, "who": 1, "overdue": 1}


def main(argv):
    if not argv or argv[0] not in ARITY or len(argv) - 1 != ARITY[argv[0]]:
        print(USAGE, file=sys.stderr)
        return 1

    cmd, args = argv[0], [a.strip() for a in argv[1:]]
    try:
        if cmd == "lend":
            cmd_lend(args[0], args[1], args[2])
        elif cmd == "return":
            cmd_return(args[0], args[1], args[2])
        elif cmd == "who":
            cmd_who(args[0])
        elif cmd == "overdue":
            cmd_overdue(args[0])
    except LibraryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: file problem: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
