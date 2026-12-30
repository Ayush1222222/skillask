#!/usr/bin/env python3
"""Track tool loans for the tool library.

Usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

Tool stock comes from tools.csv (columns: tool,count).
Loans are stored in loans.json next to this script.
Dates are YYYY-MM-DD. A loan is due LOAN_DAYS days after it was lent.
"""

import csv
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_CSV = os.path.join(HERE, "tools.csv")
LOANS_JSON = os.path.join(HERE, "loans.json")
LOAN_DAYS = 14

USAGE = """usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE"""

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def fail(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_date(text):
    if not DATE_RE.fullmatch(text):
        fail(f"invalid date {text!r}; expected YYYY-MM-DD")
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        fail(f"invalid date {text!r}; expected YYYY-MM-DD")


def load_tools():
    """Return {tool name: number owned} from tools.csv."""
    try:
        with open(TOOLS_CSV, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    except OSError as e:
        fail(f"cannot read {TOOLS_CSV}: {e}")

    tools = {}
    for row in rows:
        name = (row.get("tool") or "").strip()
        if not name:
            continue
        try:
            tools[name] = int(row["count"])
        except (KeyError, TypeError, ValueError):
            fail(f"bad count for {name!r} in tools.csv")
    return tools


def require_tool(tools, tool):
    if tool not in tools:
        fail(f"unknown tool {tool!r} (not in tools.csv)")


def load_loans():
    """Return the list of active loans from loans.json (empty if none yet)."""
    if not os.path.exists(LOANS_JSON):
        return []
    try:
        with open(LOANS_JSON, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        fail(f"cannot read {LOANS_JSON}: {e}")
    if not isinstance(data, list):
        fail(f"{LOANS_JSON} does not contain a list of loans")
    return data


def save_loans(loans):
    tmp = LOANS_JSON + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(loans, f, indent=2)
            f.write("\n")
        os.replace(tmp, LOANS_JSON)
    except OSError as e:
        fail(f"cannot write {LOANS_JSON}: {e}")


def clean_member(member):
    member = member.strip()
    if not member:
        fail("member name cannot be empty")
    return member


def cmd_lend(tool, member, date_text):
    tools = load_tools()
    require_tool(tools, tool)
    member = clean_member(member)
    lent_on = parse_date(date_text)

    loans = load_loans()
    out = sum(1 for loan in loans if loan["tool"] == tool)
    if out >= tools[tool]:
        fail(f"no {tool} available: all {tools[tool]} are on loan")

    loans.append({"tool": tool, "member": member, "lent_on": lent_on.isoformat()})
    save_loans(loans)
    print(f"Lent {tool} to {member} on {lent_on.isoformat()}.")


def cmd_return(tool, member, date_text):
    tools = load_tools()
    require_tool(tools, tool)
    member = clean_member(member)
    returned_on = parse_date(date_text)

    loans = load_loans()
    for i, loan in enumerate(loans):
        if loan["tool"] == tool and loan["member"] == member:
            break
    else:
        fail(f"{member} does not have a {tool} on loan")

    lent_on = dt.date.fromisoformat(loan["lent_on"])
    if returned_on < lent_on:
        fail(f"return date {returned_on.isoformat()} is before the lend date {lent_on.isoformat()}")

    del loans[i]
    save_loans(loans)
    print(f"Returned {tool} from {member} on {returned_on.isoformat()}.")


def cmd_who(tool):
    tools = load_tools()
    require_tool(tools, tool)
    for loan in load_loans():
        if loan["tool"] == tool:
            print(loan["member"])


def cmd_overdue(date_text):
    today = parse_date(date_text)
    for loan in load_loans():
        due = dt.date.fromisoformat(loan["lent_on"]) + dt.timedelta(days=LOAN_DAYS)
        if today > due:
            print(f"{loan['tool']}\t{loan['member']}")


def main(argv):
    if len(argv) < 2:
        fail(USAGE)
    command, args = argv[1], argv[2:]

    if command == "lend" and len(args) == 3:
        cmd_lend(*args)
    elif command == "return" and len(args) == 3:
        cmd_return(*args)
    elif command == "who" and len(args) == 1:
        cmd_who(*args)
    elif command == "overdue" and len(args) == 1:
        cmd_overdue(*args)
    else:
        fail(USAGE)


if __name__ == "__main__":
    main(sys.argv)
