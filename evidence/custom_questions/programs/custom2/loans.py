#!/usr/bin/env python3
"""Tool library loans: lend, return, who, overdue.

Standard library only. Reads tools.csv and keeps loans.json in the same
folder as this script.

Safety:
  * Every command takes a lock file (loans.json.lock) first, so volunteers
    on different laptops sharing this folder cannot overwrite each other.
  * Changes are written to a temp file and only then moved over loans.json,
    so a crash mid-write leaves the old file intact.
  * If loans.json or tools.csv is damaged, nothing is written and the
    command stops with exit code 1.
"""

import csv
import datetime
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_FILE = os.path.join(HERE, "tools.csv")
LOANS_FILE = os.path.join(HERE, "loans.json")
LOCK_FILE = LOANS_FILE + ".lock"
LOAN_DAYS = 21
LOCK_WAIT_SECONDS = 15
LOAN_KEYS = {"tool", "member", "lent", "returned"}

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

USAGE = """usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE
DATE looks like 2026-03-01."""


class LibraryError(Exception):
    """Something can't be done; the message is shown to the user."""


def parse_date(text, what="date"):
    if not DATE_RE.match(text):
        raise LibraryError(f"{what} '{text}' is not in the form YYYY-MM-DD")
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise LibraryError(f"{what} '{text}' is not a real date")


def load_tools():
    """Return {tool name: number owned} from tools.csv."""
    try:
        with open(TOOLS_FILE, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames is None or not {"tool", "count"} <= set(reader.fieldnames):
                raise LibraryError("tools.csv must have the columns 'tool,count'")
            rows = list(reader)
    except FileNotFoundError:
        raise LibraryError("tools.csv was not found next to loans.py")
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise LibraryError(f"tools.csv could not be read ({e})")

    tools = {}
    for line_no, row in enumerate(rows, start=2):
        name = (row.get("tool") or "").strip()
        count_text = (row.get("count") or "").strip()
        if not name or not count_text.isdigit():
            raise LibraryError(f"tools.csv line {line_no} is bad: {row}")
        if name in tools:
            raise LibraryError(f"tools.csv lists '{name}' more than once")
        tools[name] = int(count_text)
    return tools


def load_loans():
    """Return the list of loans. A missing file means no loans yet."""
    if not os.path.exists(LOANS_FILE):
        return []
    try:
        with open(LOANS_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise LibraryError(
            f"loans.json is damaged ({e}). Nothing was changed. "
            "Restore it from a backup, then try again."
        )
    problem = check_loans_shape(data)
    if problem:
        raise LibraryError(
            f"loans.json is damaged ({problem}). Nothing was changed. "
            "Restore it from a backup, then try again."
        )
    return data["loans"]


def check_loans_shape(data):
    """Return a description of the first problem found, or None if fine."""
    if not isinstance(data, dict) or not isinstance(data.get("loans"), list):
        return 'top level must be {"loans": [...]}'
    for i, loan in enumerate(data["loans"], start=1):
        if not isinstance(loan, dict) or set(loan) != LOAN_KEYS:
            return f"loan {i} does not have exactly the fields {sorted(LOAN_KEYS)}"
        if not isinstance(loan["tool"], str) or not isinstance(loan["member"], str):
            return f"loan {i} has a non-text tool or member"
        try:
            lent = parse_date(loan["lent"], "lent date")
            if loan["returned"] is not None:
                returned = parse_date(loan["returned"], "returned date")
                if returned < lent:
                    return f"loan {i} is returned before it was lent"
        except LibraryError as e:
            return f"loan {i}: {e}"
    return None


def save_loans(data):
    """Write to a temp file, then move it over loans.json in one step."""
    tmp = LOANS_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, LOANS_FILE)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


class FolderLock:
    """Lock shared by all laptops using this folder (lock file, created exclusively)."""

    def __enter__(self):
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                self.fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise LibraryError(
                        "another change is in progress, or an earlier run stopped "
                        f"and left {os.path.basename(LOCK_FILE)} behind. If nobody "
                        "is running loans.py, delete that file and try again."
                    )
                time.sleep(0.5)

    def __exit__(self, *exc_info):
        os.close(self.fd)
        try:
            os.remove(LOCK_FILE)
        except FileNotFoundError:
            pass
        return False


def resolve_tool(tools, name):
    """Match a tool name ignoring case; return the name as written in tools.csv."""
    name = name.strip()
    for known in tools:
        if known.casefold() == name.casefold():
            return known
    raise LibraryError(f"'{name}' is not in tools.csv")


def clean_member(name):
    name = name.strip()
    if not name:
        raise LibraryError("member name is empty")
    return name


def open_loans_for(loans, tool):
    return [l for l in loans if l["tool"] == tool and l["returned"] is None]


def cmd_lend(tool_arg, member_arg, date_arg):
    member = clean_member(member_arg)
    day = parse_date(date_arg)
    with FolderLock():
        tools = load_tools()
        loans = load_loans()
        tool = resolve_tool(tools, tool_arg)
        out = len(open_loans_for(loans, tool))
        if out >= tools[tool]:
            raise LibraryError(
                f"no {tool} is free: all {tools[tool]} are on loan"
            )
        loans.append({
            "tool": tool,
            "member": member,
            "lent": day.isoformat(),
            "returned": None,
        })
        save_loans({"loans": loans})
    print(f"Lent {tool} to {member} on {day.isoformat()}.")
    return 0


def cmd_return(tool_arg, member_arg, date_arg):
    member = clean_member(member_arg)
    day = parse_date(date_arg)
    with FolderLock():
        tools = load_tools()
        loans = load_loans()
        tool = resolve_tool(tools, tool_arg)
        matches = [
            l for l in open_loans_for(loans, tool) if l["member"] == member
        ]
        if not matches:
            raise LibraryError(f"{member} has no open loan of {tool}")
        loan = min(matches, key=lambda l: l["lent"])  # oldest open loan
        if day < datetime.date.fromisoformat(loan["lent"]):
            raise LibraryError(
                f"return date {day.isoformat()} is before the loan date {loan['lent']}"
            )
        loan["returned"] = day.isoformat()
        save_loans({"loans": loans})
    print(f"Returned {tool} from {member} on {day.isoformat()}.")
    return 0


def cmd_who(tool_arg):
    tools = load_tools()
    loans = load_loans()
    tool = resolve_tool(tools, tool_arg)
    for loan in sorted(open_loans_for(loans, tool), key=lambda l: l["lent"]):
        print(loan["member"])
    return 0


def cmd_overdue(date_arg):
    today = parse_date(date_arg)
    loans = load_loans()
    for loan in sorted(loans, key=lambda l: (l["tool"], l["lent"])):
        if loan["returned"] is not None:
            continue
        lent = datetime.date.fromisoformat(loan["lent"])
        if (today - lent).days > LOAN_DAYS:
            print(f"{loan['tool']}\t{loan['member']}")
    return 0


def main(argv):
    if not argv:
        print(USAGE, file=sys.stderr)
        return 1
    command, args = argv[0], argv[1:]
    try:
        if command == "lend" and len(args) == 3:
            return cmd_lend(*args)
        if command == "return" and len(args) == 3:
            return cmd_return(*args)
        if command == "who" and len(args) == 1:
            return cmd_who(*args)
        if command == "overdue" and len(args) == 1:
            return cmd_overdue(*args)
        print(USAGE, file=sys.stderr)
        return 1
    except LibraryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: could not access the files ({e}). "
              "loans.json was not changed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
