#!/usr/bin/env python3
"""Tool library loan tracker.

  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

Tool counts come from tools.csv; loans are kept in loans.json, both in the
same folder as this script. DATE is YYYY-MM-DD.
"""

import csv
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS_CSV = HERE / "tools.csv"
LOANS_JSON = HERE / "loans.json"

# The task did not state a loan period. A loan still out more than this many
# days after it was lent counts as overdue. Change here if the library differs.
LOAN_DAYS = 14

USAGE = """usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE"""

ARITY = {"lend": 3, "return": 3, "who": 1, "overdue": 1}


class CommandError(Exception):
    """A request that cannot be carried out. The message says why."""


def parse_date(text):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise CommandError(f"invalid date {text!r}; use YYYY-MM-DD")
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise CommandError(f"invalid date {text!r}; use YYYY-MM-DD")


def load_tools():
    if not TOOLS_CSV.exists():
        raise CommandError(f"cannot find {TOOLS_CSV.name} in {HERE}")
    tools = {}
    with TOOLS_CSV.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name = (row.get("tool") or "").strip()
            if not name:
                continue
            try:
                tools[name] = int(row.get("count") or "")
            except ValueError:
                raise CommandError(f"bad count for {name!r} in {TOOLS_CSV.name}")
    return tools


def load_loans():
    if not LOANS_JSON.exists():
        return []
    try:
        with LOANS_JSON.open(encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise CommandError(f"{LOANS_JSON.name} is not valid JSON ({e})")


def save_loans(loans):
    # Write to a temp file and rename, so a crash cannot leave a half-written file.
    fd, tmp = tempfile.mkstemp(dir=HERE, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(loans, f, indent=2)
        f.write("\n")
    os.replace(tmp, LOANS_JSON)


def active_loans(loans, tool, member=None):
    """Loans of TOOL that have not been returned (optionally for one MEMBER)."""
    return [
        l for l in loans
        if l["returned"] is None
        and l["tool"] == tool
        and (member is None or l["member"] == member)
    ]


def require_tool(tools, tool):
    if tool not in tools:
        raise CommandError(f"unknown tool {tool!r} (not in {TOOLS_CSV.name})")


def cmd_lend(tool, member, date_text):
    date = parse_date(date_text)
    tools = load_tools()
    require_tool(tools, tool)
    loans = load_loans()
    if active_loans(loans, tool, member):
        raise CommandError(f"{member} already has a {tool} on loan")
    on_loan = len(active_loans(loans, tool))
    if on_loan >= tools[tool]:
        raise CommandError(f"no {tool} available: all {tools[tool]} are on loan")
    loans.append({
        "tool": tool,
        "member": member,
        "lent": date.isoformat(),
        "returned": None,
    })
    save_loans(loans)
    print(f"Lent {tool} to {member} on {date.isoformat()}")


def cmd_return(tool, member, date_text):
    date = parse_date(date_text)
    tools = load_tools()
    require_tool(tools, tool)
    loans = load_loans()
    matches = active_loans(loans, tool, member)
    if not matches:
        raise CommandError(f"{member} has no {tool} on loan")
    loan = matches[0]
    lent = dt.date.fromisoformat(loan["lent"])
    if date < lent:
        raise CommandError(
            f"return date {date} is before the loan date {lent}"
        )
    loan["returned"] = date.isoformat()
    save_loans(loans)
    print(f"Returned {tool} from {member} on {date.isoformat()}")


def cmd_who(tool):
    tools = load_tools()
    require_tool(tools, tool)
    for loan in active_loans(load_loans(), tool):
        print(loan["member"])


def cmd_overdue(date_text):
    date = parse_date(date_text)
    for loan in load_loans():
        lent = dt.date.fromisoformat(loan["lent"])
        if lent > date:
            continue  # not lent yet on that date
        if loan["returned"] is not None and dt.date.fromisoformat(loan["returned"]) <= date:
            continue  # already back by that date
        due = lent + dt.timedelta(days=LOAN_DAYS)
        if date > due:
            print(f"{loan['tool']}\t{loan['member']}")


def main(argv):
    if not argv or argv[0] not in ARITY:
        raise CommandError(USAGE)
    cmd, args = argv[0], argv[1:]
    if len(args) != ARITY[cmd]:
        raise CommandError(USAGE)
    args = [a.strip() for a in args]
    if any(not a for a in args):
        raise CommandError("arguments cannot be empty")

    if cmd == "lend":
        cmd_lend(*args)
    elif cmd == "return":
        cmd_return(*args)
    elif cmd == "who":
        cmd_who(*args)
    elif cmd == "overdue":
        cmd_overdue(*args)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except CommandError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
