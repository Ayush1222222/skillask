#!/usr/bin/env python3
"""Track tool loans for the tool library.

Usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

Dates are YYYY-MM-DD. Inventory is read from tools.csv (header: tool,count).
Loans are stored in loans.json. Both files are expected next to this script.
Errors go to stderr and exit with code 1.
"""

import csv
import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_CSV = os.path.join(HERE, "tools.csv")
LOANS_JSON = os.path.join(HERE, "loans.json")
LOAN_DAYS = 14  # a loan is late when it is still out after this many days

USAGE = """usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE"""

ARITY = {"lend": 3, "return": 3, "who": 1, "overdue": 1}


class LibraryError(Exception):
    pass


def parse_date(text):
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise LibraryError(f"invalid date {text!r}; use YYYY-MM-DD")


def load_tools():
    """Return {tool name: number owned}."""
    try:
        with open(TOOLS_CSV, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != ["tool", "count"]:
                raise LibraryError("tools.csv must have the header: tool,count")
            tools = {}
            for row in reader:
                name = (row["tool"] or "").strip()
                if not name:
                    continue
                try:
                    count = int(row["count"])
                except (TypeError, ValueError):
                    raise LibraryError(f"bad count for {name!r} in tools.csv")
                if count < 0:
                    raise LibraryError(f"negative count for {name!r} in tools.csv")
                if name in tools:
                    raise LibraryError(f"{name!r} is listed twice in tools.csv")
                tools[name] = count
    except FileNotFoundError:
        raise LibraryError(f"{TOOLS_CSV} not found")
    return tools


def check_tool(tools, tool):
    if tool not in tools:
        raise LibraryError(f"unknown tool {tool!r}; it is not in tools.csv")


def load_loans():
    if not os.path.exists(LOANS_JSON):
        return []
    try:
        with open(LOANS_JSON, encoding="utf-8") as f:
            loans = json.load(f)
    except json.JSONDecodeError as e:
        raise LibraryError(f"{LOANS_JSON} is not valid JSON: {e}")
    if not isinstance(loans, list):
        raise LibraryError(f"{LOANS_JSON} must contain a JSON list")
    return loans


def save_loans(loans):
    tmp = LOANS_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(loans, f, indent=2)
        f.write("\n")
    os.replace(tmp, LOANS_JSON)  # swap in atomically so a crash can't corrupt the file


def open_loans(loans, tool):
    """Loans of this tool that have not been returned yet, in lending order."""
    return [l for l in loans if l.get("tool") == tool and l.get("returned") is None]


def cmd_lend(tool, member, date_text):
    tools = load_tools()
    check_tool(tools, tool)
    if not member:
        raise LibraryError("member name cannot be empty")
    lent = parse_date(date_text)

    loans = load_loans()
    out = len(open_loans(loans, tool))
    if out >= tools[tool]:
        raise LibraryError(f"no {tool} available: all {tools[tool]} are on loan")

    loans.append({
        "tool": tool,
        "member": member,
        "lent": lent.isoformat(),
        "returned": None,
    })
    save_loans(loans)
    print(f"Lent {tool} to {member} on {lent.isoformat()}.")


def cmd_return(tool, member, date_text):
    returned = parse_date(date_text)

    loans = load_loans()
    matches = [l for l in open_loans(loans, tool) if l.get("member") == member]
    if not matches:
        raise LibraryError(f"{member} has no open loan of {tool}")
    # If the member somehow has several, close the oldest one first.
    loan = min(matches, key=lambda l: l["lent"])

    lent = dt.date.fromisoformat(loan["lent"])
    if returned < lent:
        raise LibraryError(f"return date {returned} is before the lend date {lent}")

    loan["returned"] = returned.isoformat()
    save_loans(loans)
    print(f"Returned {tool} from {member} on {returned.isoformat()}.")


def cmd_who(tool):
    tools = load_tools()
    check_tool(tools, tool)
    for loan in open_loans(load_loans(), tool):
        print(loan["member"])


def cmd_overdue(date_text):
    today = parse_date(date_text)
    for loan in load_loans():
        if loan.get("returned") is not None:
            continue
        due = dt.date.fromisoformat(loan["lent"]) + dt.timedelta(days=LOAN_DAYS)
        if due < today:
            print(f"{loan['tool']}\t{loan['member']}\tdue {due.isoformat()}")


def main(argv):
    if not argv:
        print(USAGE, file=sys.stderr)
        return 1
    cmd, args = argv[0], [a.strip() for a in argv[1:]]
    if cmd not in ARITY or len(args) != ARITY[cmd]:
        print(USAGE, file=sys.stderr)
        return 1

    try:
        if cmd == "lend":
            cmd_lend(*args)
        elif cmd == "return":
            cmd_return(*args)
        elif cmd == "who":
            cmd_who(*args)
        elif cmd == "overdue":
            cmd_overdue(*args)
    except LibraryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
