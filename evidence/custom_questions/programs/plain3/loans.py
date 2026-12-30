#!/usr/bin/env python3
"""Track tool loans for the tool library.

Usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

Tool stock comes from tools.csv (columns: tool,count).
Active loans are stored in loans.json. Both files live next to this script.
Dates are ISO format, e.g. 2026-03-01.
"""

import csv
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_FILE = os.path.join(HERE, "tools.csv")
LOANS_FILE = os.path.join(HERE, "loans.json")

# A loan is overdue when it is still out more than this many days after it was lent.
LOAN_DAYS = 14

USAGE = """usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE"""


class LoanError(Exception):
    pass


def parse_date(text):
    try:
        return datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        raise LoanError(f"invalid date {text!r}; use YYYY-MM-DD, e.g. 2026-03-01")


def load_stock():
    """Return {tool name: number owned} from tools.csv."""
    try:
        with open(TOOLS_FILE, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        raise LoanError(f"missing {TOOLS_FILE}")
    stock = {}
    for row in rows:
        name = (row.get("tool") or "").strip()
        if not name:
            continue
        try:
            stock[name] = int((row.get("count") or "").strip())
        except ValueError:
            raise LoanError(f"tools.csv: bad count for {name!r}")
    return stock


def load_loans():
    """Return the list of active loans from loans.json (empty if absent)."""
    if not os.path.exists(LOANS_FILE):
        return []
    try:
        with open(LOANS_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise LoanError(f"loans.json is not valid JSON: {e}")
    if not isinstance(data, list):
        raise LoanError("loans.json must contain a list")
    return data


def save_loans(loans):
    tmp = LOANS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(loans, f, indent=2)
        f.write("\n")
    os.replace(tmp, LOANS_FILE)  # atomic on the same filesystem


def clean_name(value, what):
    value = value.strip()
    if not value:
        raise LoanError(f"{what} cannot be empty")
    return value


def check_tool(tool, stock):
    if tool not in stock:
        raise LoanError(f"unknown tool {tool!r} (not in tools.csv)")


def cmd_lend(tool, member, date_text):
    stock = load_stock()
    check_tool(tool, stock)
    member = clean_name(member, "member")
    day = parse_date(date_text)
    loans = load_loans()

    out = [l for l in loans if l["tool"] == tool]
    if len(out) >= stock[tool]:
        raise LoanError(
            f"no {tool} available: all {stock[tool]} are on loan"
        )

    loans.append({"tool": tool, "member": member, "lent": day.isoformat()})
    save_loans(loans)
    print(f"lent {tool} to {member} on {day.isoformat()}")


def cmd_return(tool, member, date_text):
    stock = load_stock()
    check_tool(tool, stock)
    member = clean_name(member, "member")
    day = parse_date(date_text)
    loans = load_loans()

    # Find this member's open loan of the tool; return the oldest one.
    matches = [
        (i, l) for i, l in enumerate(loans)
        if l["tool"] == tool and l["member"] == member
    ]
    if not matches:
        raise LoanError(f"{member!r} has no open loan of {tool!r}")

    index, loan = matches[0]
    lent = datetime.date.fromisoformat(loan["lent"])
    if day < lent:
        raise LoanError(
            f"return date {day.isoformat()} is before the loan date {lent.isoformat()}"
        )

    del loans[index]
    save_loans(loans)
    print(f"{member} returned {tool} on {day.isoformat()}")


def cmd_who(tool):
    stock = load_stock()
    check_tool(tool, stock)
    seen = []
    for loan in load_loans():
        if loan["tool"] == tool and loan["member"] not in seen:
            seen.append(loan["member"])
    for member in seen:
        print(member)


def cmd_overdue(date_text):
    day = parse_date(date_text)
    for loan in load_loans():
        lent = datetime.date.fromisoformat(loan["lent"])
        if (day - lent).days > LOAN_DAYS:
            print(f"{loan['tool']}\t{loan['member']}\tlent {lent.isoformat()}")


def main(argv):
    if len(argv) < 2:
        raise LoanError(USAGE)
    cmd, args = argv[1], argv[2:]
    if cmd == "lend" and len(args) == 3:
        cmd_lend(*args)
    elif cmd == "return" and len(args) == 3:
        cmd_return(*args)
    elif cmd == "who" and len(args) == 1:
        cmd_who(*args)
    elif cmd == "overdue" and len(args) == 1:
        cmd_overdue(*args)
    else:
        raise LoanError(USAGE)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except LoanError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
    except (OSError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
