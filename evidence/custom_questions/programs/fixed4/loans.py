#!/usr/bin/env python3
"""Tool library loans.

Commands:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

Dates look like 2026-03-01. Tools are listed in tools.csv (columns: tool,count).
Loans are kept in loans.json, next to this script.

Safety:
  * Changes are written to a temp file and then swapped in, so a crash or
    power cut leaves the old loans.json intact.
  * A lock file (loans.json.lock) stops two laptops from changing loans at
    the same moment.
  * If loans.json cannot be read or is malformed, it is left untouched and
    the command stops with exit code 1.
  * Any refused action prints the reason to stderr and exits with code 1.
"""

import csv
import datetime
import json
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_FILE = os.path.join(HERE, "tools.csv")
LOANS_FILE = os.path.join(HERE, "loans.json")
LOCK_FILE = LOANS_FILE + ".lock"

LOAN_DAYS = 7          # loan period used to work out the due date (assumed; confirm)
LOCK_WAIT_SECONDS = 60  # how long to wait for another volunteer's save

DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

USAGE = """usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE"""


class LoanError(Exception):
    """An action cannot be done. The message says why."""


# ---------- helpers ----------

def parse_date(text):
    if not isinstance(text, str) or not DATE_RE.fullmatch(text):
        raise LoanError(f"bad date {text!r}: use YYYY-MM-DD, e.g. 2026-03-01")
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise LoanError(f"bad date {text!r}: that is not a real calendar date")


def clean_name(value, what):
    name = (value or "").strip()
    if not name:
        raise LoanError(f"{what} name is empty")
    return name


def load_tools():
    """Return {casefolded name: (name, count)} from tools.csv."""
    try:
        with open(TOOLS_FILE, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames is None or not {"tool", "count"} <= set(reader.fieldnames):
                raise LoanError("tools.csv must have a header row: tool,count")
            rows = list(reader)
    except FileNotFoundError:
        raise LoanError(f"{TOOLS_FILE} not found")
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise LoanError(f"could not read tools.csv: {e}")

    tools = {}
    for number, row in enumerate(rows, start=2):
        name = (row.get("tool") or "").strip()
        if not name:
            continue  # blank line
        try:
            count = int((row.get("count") or "").strip())
        except ValueError:
            raise LoanError(f"tools.csv line {number}: count for {name!r} is not a whole number")
        if count < 0:
            raise LoanError(f"tools.csv line {number}: count for {name!r} is negative")
        key = name.casefold()
        if key in tools:
            raise LoanError(f"tools.csv line {number}: {name!r} is listed twice")
        tools[key] = (name, count)
    return tools


def find_tool(tools, name):
    key = clean_name(name, "tool").casefold()
    if key not in tools:
        known = ", ".join(sorted(v[0] for v in tools.values())) or "none"
        raise LoanError(f"unknown tool {name.strip()!r}. Tools in tools.csv: {known}")
    return tools[key]


def _stored_date(value):
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        raise ValueError(f"bad date {value!r}")
    return datetime.date.fromisoformat(value)


def _check_loans(data):
    if not isinstance(data, dict) or not isinstance(data.get("loans"), list):
        raise ValueError('top level must be an object with a "loans" list')
    loans = []
    for i, item in enumerate(data["loans"], start=1):
        if not isinstance(item, dict):
            raise ValueError(f"loan {i} is not an object")
        tool, member = item.get("tool"), item.get("member")
        if not isinstance(tool, str) or not tool.strip():
            raise ValueError(f"loan {i} has no tool")
        if not isinstance(member, str) or not member.strip():
            raise ValueError(f"loan {i} has no member")
        lent = _stored_date(item.get("lent"))
        returned = None if item.get("returned") is None else _stored_date(item.get("returned"))
        if returned is not None and returned < lent:
            raise ValueError(f"loan {i} is returned before it was lent")
        loans.append({"tool": tool, "member": member, "lent": lent, "returned": returned})
    return loans


def load_loans():
    """Return the list of loans. A missing file means no loans yet."""
    if not os.path.exists(LOANS_FILE):
        return []
    try:
        with open(LOANS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return _check_loans(data)
    except (OSError, UnicodeDecodeError) as e:
        problem = f"could not read it ({e})"
    except (ValueError, TypeError, KeyError) as e:
        problem = f"it is damaged or malformed ({e})"
    raise LoanError(
        f"{LOANS_FILE} {problem}. It has NOT been changed. "
        "Restore it from a backup or repair it by hand, then try again."
    )


def save_loans(loans):
    """Write loans.json atomically: temp file first, then swap it in."""
    payload = {
        "loans": [
            {
                "tool": loan["tool"],
                "member": loan["member"],
                "lent": loan["lent"].isoformat(),
                "returned": loan["returned"].isoformat() if loan["returned"] else None,
            }
            for loan in loans
        ]
    }
    text = json.dumps(payload, indent=2) + "\n"
    try:
        fd, tmp_path = tempfile.mkstemp(dir=HERE, prefix=".loans-", suffix=".tmp")
    except OSError as e:
        raise LoanError(f"could not create a temp file to save loans ({e}); loans.json is unchanged")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, LOANS_FILE)
    except OSError as e:
        _remove_quietly(tmp_path)
        raise LoanError(f"could not save loans.json ({e}); it is unchanged. Try again.")
    except BaseException:
        _remove_quietly(tmp_path)
        raise


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


class FileLock:
    """Lock file shared by all laptops using this folder."""

    def __enter__(self):
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise LoanError(
                        f"another save has held {LOCK_FILE} for over {LOCK_WAIT_SECONDS} seconds. "
                        "If nobody is entering loans right now, delete that file and try again."
                    )
                time.sleep(0.2)
                continue
            except OSError as e:
                raise LoanError(f"could not create lock file {LOCK_FILE} ({e})")
            with os.fdopen(fd, "w") as f:
                f.write(f"{os.getpid()}\n")
            return self

    def __exit__(self, exc_type, exc, tb):
        _remove_quietly(LOCK_FILE)
        return False


def is_open(loan):
    return loan["returned"] is None


def same_tool(loan, tool_name):
    return loan["tool"].casefold() == tool_name.casefold()


def same_member(loan, member):
    return loan["member"].strip().casefold() == member.casefold()


# ---------- commands ----------

def cmd_lend(tool_arg, member_arg, date_arg):
    lent = parse_date(date_arg)
    member = clean_name(member_arg, "member")
    tool, count = find_tool(load_tools(), tool_arg)

    with FileLock():
        loans = load_loans()
        out = [l for l in loans if is_open(l) and same_tool(l, tool)]
        for loan in out:
            if same_member(loan, member):
                raise LoanError(f"{member} already has a {tool} on loan since {loan['lent']}")
        if len(out) >= count:
            raise LoanError(f"no {tool} free: all {count} are on loan")
        loans.append({"tool": tool, "member": member, "lent": lent, "returned": None})
        save_loans(loans)

    due = lent + datetime.timedelta(days=LOAN_DAYS)
    print(f"Lent {tool} to {member} on {lent}. Due back {due}.")
    return 0


def cmd_return(tool_arg, member_arg, date_arg):
    returned = parse_date(date_arg)
    member = clean_name(member_arg, "member")
    tool, _ = find_tool(load_tools(), tool_arg)

    with FileLock():
        loans = load_loans()
        matches = [l for l in loans if is_open(l) and same_tool(l, tool) and same_member(l, member)]
        if not matches:
            raise LoanError(f"no open loan of {tool} to {member}; nothing to return")
        loan = matches[0]
        if returned < loan["lent"]:
            raise LoanError(f"return date {returned} is before the loan date {loan['lent']}")
        loan["returned"] = returned
        save_loans(loans)

    print(f"Returned {tool} from {member} on {returned}.")
    return 0


def cmd_who(tool_arg):
    tool, _ = find_tool(load_tools(), tool_arg)
    for loan in load_loans():
        if is_open(loan) and same_tool(loan, tool):
            print(loan["member"])
    return 0


def cmd_overdue(date_arg):
    day = parse_date(date_arg)
    for loan in load_loans():
        # On `day`, the loan was out (lent on or before it, not yet returned)
        # and its due date had already passed.
        if loan["lent"] > day:
            continue
        if loan["returned"] is not None and loan["returned"] <= day:
            continue
        due = loan["lent"] + datetime.timedelta(days=LOAN_DAYS)
        if due < day:
            print(f"{loan['tool']}: {loan['member']} (due {due})")
    return 0


# ---------- entry point ----------

def main(argv):
    if not argv:
        raise LoanError(USAGE)
    command, args = argv[0], argv[1:]
    arity = {"lend": 3, "return": 3, "who": 1, "overdue": 1}
    if command not in arity:
        raise LoanError(f"unknown command {command!r}\n{USAGE}")
    if len(args) != arity[command]:
        raise LoanError(f"{command} needs {arity[command]} argument(s)\n{USAGE}")

    if command == "lend":
        return cmd_lend(*args)
    if command == "return":
        return cmd_return(*args)
    if command == "who":
        return cmd_who(*args)
    return cmd_overdue(*args)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except LoanError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
