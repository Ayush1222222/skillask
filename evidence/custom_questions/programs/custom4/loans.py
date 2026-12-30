#!/usr/bin/env python3
"""Tool library loans.

  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

DATE looks like 2026-03-01. Files are read from the folder this script is in:
  tools.csv   tool,count   (how many of each tool the library owns)
  loans.json  the loan records (created on the first lend)

A loan lasts 21 days. It is due on lend date + 21 and is late on any day after
that. A member with a late loan cannot borrow anything else until it is back.

Several volunteers may run this at once on laptops sharing the folder. Changes
are made under a lock file (loans.json.lock), and loans.json is replaced as a
whole through a temp file, so a crash or a power cut leaves the old file intact.
If loans.json is damaged, the script leaves it untouched and exits with code 1.

Exit code 0 = done. Exit code 1 = refused or failed, with the reason on stderr.
"""

import csv
import datetime as dt
import json
import os
import re
import sys
import time

LOAN_DAYS = 21
LOCK_WAIT_SECONDS = 30.0

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_CSV = os.path.join(HERE, "tools.csv")
LOANS_JSON = os.path.join(HERE, "loans.json")
LOANS_TMP = LOANS_JSON + ".tmp"
LOCK_FILE = LOANS_JSON + ".lock"

USAGE = """usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE"""


class LibraryError(Exception):
    """Something cannot be done. The message says why."""


# ---------- small helpers ----------

def parse_date(text):
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise LibraryError(f"bad date {text!r}: use YYYY-MM-DD, for example 2026-03-01")
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise LibraryError(f"bad date {text!r}: not a real calendar date")


def fmt(day):
    return day.isoformat()


def due_date(lent):
    return lent + dt.timedelta(days=LOAN_DAYS)


def same_text(a, b):
    return a.strip().casefold() == b.strip().casefold()


def clean_member(text):
    name = (text or "").strip()
    if not name:
        raise LibraryError("member name is empty")
    return name


def find_tool(tools, name):
    for known in tools:
        if same_text(known, name or ""):
            return known
    raise LibraryError(
        f"unknown tool {name!r}. Known tools: {', '.join(sorted(tools))}"
    )


def is_out_on(loan, day):
    """True if the loan was with the member on this day."""
    lent = parse_date(loan["lent"])
    if lent > day:
        return False
    if loan["returned"] is None:
        return True
    return parse_date(loan["returned"]) > day


def is_late_on(loan, day):
    """True if the loan was out on this day and past its due date."""
    return is_out_on(loan, day) and day > due_date(parse_date(loan["lent"]))


# ---------- reading tools.csv and loans.json ----------

def load_tools():
    try:
        with open(TOOLS_CSV, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        raise LibraryError(f"tools.csv not found in {HERE}")
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise LibraryError(f"cannot read tools.csv: {e}")

    tools = {}
    for row in rows:
        name = (row.get("tool") or "").strip()
        count_text = (row.get("count") or "").strip()
        if not name:
            continue
        if not count_text.isdigit():
            raise LibraryError(f"tools.csv: count for {name!r} is not a number: {count_text!r}")
        if any(same_text(name, other) for other in tools):
            raise LibraryError(f"tools.csv: tool {name!r} is listed twice")
        tools[name] = int(count_text)
    if not tools:
        raise LibraryError("tools.csv lists no tools")
    return tools


def damaged(reason):
    return LibraryError(
        f"loans.json is damaged: {reason}. "
        "Nothing has been changed. Fix or restore loans.json by hand, then run again."
    )


def check_loan(loan, number):
    if not isinstance(loan, dict):
        raise damaged(f"loan {number} is not an object")
    for key in ("tool", "member", "lent", "returned"):
        if key not in loan:
            raise damaged(f"loan {number} has no {key!r} field")
    for key in ("tool", "member"):
        if not isinstance(loan[key], str) or not loan[key].strip():
            raise damaged(f"loan {number} has an empty or invalid {key!r}")
    try:
        parse_date(loan["lent"])
        if loan["returned"] is not None:
            parse_date(loan["returned"])
    except LibraryError as e:
        raise damaged(f"loan {number} has a bad date: {e}")


def load_loans():
    """Return the loan list. A missing file means no loans yet."""
    try:
        with open(LOANS_JSON, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as e:
        raise LibraryError(f"cannot read loans.json: {e}. Nothing has been changed.")

    try:
        data = json.loads(text)
    except ValueError as e:
        raise damaged(f"not valid JSON ({e})")
    if not isinstance(data, dict) or not isinstance(data.get("loans"), list):
        raise damaged('top level must be {"loans": [...]}')

    loans = data["loans"]
    for number, loan in enumerate(loans, start=1):
        check_loan(loan, number)
    return loans


def save_loans(loans):
    """Write the whole list to a temp file, then swap it in. Never edits loans.json in place."""
    try:
        with open(LOANS_TMP, "w", encoding="utf-8") as f:
            json.dump({"loans": loans}, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(LOANS_TMP, LOANS_JSON)
    except OSError as e:
        try:
            os.remove(LOANS_TMP)
        except OSError:
            pass
        raise LibraryError(f"could not save loans.json ({e}). Nothing has been changed.")


class FileLock:
    """Lock file created with O_EXCL, so only one process can hold it at a time."""

    def __enter__(self):
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise LibraryError(
                        "another volunteer is saving right now. Wait a minute and try again. "
                        f"If nobody is using the library and this keeps happening, "
                        f"delete {os.path.basename(LOCK_FILE)} (it is safe to delete then)."
                    )
                time.sleep(0.2)
                continue
            except OSError as e:
                raise LibraryError(f"cannot create lock file {LOCK_FILE}: {e}")
            try:
                os.write(fd, f"pid {os.getpid()} at {time.ctime()}\n".encode())
            finally:
                os.close(fd)
            return self

    def __exit__(self, exc_type, exc, tb):
        try:
            os.remove(LOCK_FILE)
        except FileNotFoundError:
            pass
        return False


# ---------- commands ----------

def cmd_lend(tool_arg, member_arg, date_arg):
    tools = load_tools()
    tool = find_tool(tools, tool_arg)
    member = clean_member(member_arg)
    day = parse_date(date_arg)

    with FileLock():
        loans = load_loans()

        late = [
            l for l in loans
            if same_text(l["member"], member) and is_late_on(l, day)
        ]
        if late:
            l = late[0]
            due = fmt(due_date(parse_date(l["lent"])))
            raise LibraryError(
                f"{member} has a late loan: {l['tool']}, due back {due}. "
                "It must be returned before they can borrow again."
            )

        if any(
            same_text(l["member"], member) and same_text(l["tool"], tool) and l["returned"] is None
            for l in loans
        ):
            raise LibraryError(f"{member} already has a {tool} out.")

        out = [l for l in loans if same_text(l["tool"], tool) and l["returned"] is None]
        if len(out) >= tools[tool]:
            raise LibraryError(
                f"no {tool} free: all {tools[tool]} are out."
            )

        loans.append({
            "tool": tool,
            "member": member,
            "lent": fmt(day),
            "returned": None,
        })
        save_loans(loans)

    print(f"Lent {tool} to {member} on {fmt(day)}. Due back {fmt(due_date(day))}.")


def cmd_return(tool_arg, member_arg, date_arg):
    tools = load_tools()
    tool = find_tool(tools, tool_arg)
    member = clean_member(member_arg)
    day = parse_date(date_arg)

    with FileLock():
        loans = load_loans()
        matches = [
            l for l in loans
            if same_text(l["tool"], tool) and same_text(l["member"], member) and l["returned"] is None
        ]
        if not matches:
            raise LibraryError(f"{member} does not have a {tool} out, so nothing to return.")

        loan = matches[0]
        lent = parse_date(loan["lent"])
        if day < lent:
            raise LibraryError(f"return date {fmt(day)} is before the loan date {fmt(lent)}.")

        due = due_date(lent)
        loan["returned"] = fmt(day)
        save_loans(loans)

    message = f"Returned {tool} from {member} on {fmt(day)}."
    if day > due:
        message += f" It was late (due {fmt(due)})."
    print(message)


def cmd_who(tool_arg):
    tools = load_tools()
    tool = find_tool(tools, tool_arg)
    loans = load_loans()
    out = sorted(
        (l for l in loans if same_text(l["tool"], tool) and l["returned"] is None),
        key=lambda l: parse_date(l["lent"]),
    )
    for l in out:
        print(l["member"])


def cmd_overdue(date_arg):
    day = parse_date(date_arg)
    loans = load_loans()
    late = sorted(
        (l for l in loans if is_late_on(l, day)),
        key=lambda l: parse_date(l["lent"]),
    )
    for l in late:
        print(f"{l['tool']}\t{l['member']}")


def main(argv):
    if not argv:
        raise LibraryError(USAGE)
    cmd, args = argv[0], argv[1:]

    if cmd == "lend" and len(args) == 3:
        cmd_lend(*args)
    elif cmd == "return" and len(args) == 3:
        cmd_return(*args)
    elif cmd == "who" and len(args) == 1:
        cmd_who(*args)
    elif cmd == "overdue" and len(args) == 1:
        cmd_overdue(*args)
    else:
        raise LibraryError(USAGE)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except LibraryError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
