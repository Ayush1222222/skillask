#!/usr/bin/env python3
"""Tool library loans.

Usage:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL
  python loans.py overdue DATE

DATE looks like 2026-03-01. Data files live in the same folder as this script:
  tools.csv   tool,count      (how many of each tool we own)
  loans.json  every loan ever made, with its lend and return dates

Safety:
  * Writes take a lock file (loans.lock) so volunteers on different laptops
    sharing the folder do not overwrite each other.
  * loans.json is replaced in one step (write temp file, then rename), so a
    crash mid-save leaves either the old file or the new one, never half of one.
  * If loans.json cannot be read or fails validation, the script reports it
    and stops without touching the file.
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS_CSV = HERE / "tools.csv"
LOANS_JSON = HERE / "loans.json"
LOCK_FILE = HERE / "loans.lock"

LOAN_DAYS = 21
LOCK_WAIT_SECONDS = 20
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

USAGE = (
    "usage:\n"
    "  python loans.py lend TOOL MEMBER DATE\n"
    "  python loans.py return TOOL MEMBER DATE\n"
    "  python loans.py who TOOL\n"
    "  python loans.py overdue DATE"
)


class LibraryError(Exception):
    """A request that cannot be carried out. The message says why."""


class DamagedDataError(LibraryError):
    """loans.json exists but cannot be trusted. It is left untouched."""


# ---------------------------------------------------------------- parsing

def parse_date(text):
    if not isinstance(text, str) or not DATE_RE.fullmatch(text.strip()):
        raise LibraryError(f"bad date {text!r}; use YYYY-MM-DD, e.g. 2026-03-01")
    try:
        return dt.date.fromisoformat(text.strip())
    except ValueError:
        raise LibraryError(f"bad date {text!r}; that is not a real calendar date")


def clean_name(text, what):
    name = " ".join(str(text).split())
    if not name:
        raise LibraryError(f"{what} cannot be empty")
    return name


# ---------------------------------------------------------------- tools.csv

def load_tools():
    """Return {lowercase tool name: (display name, count owned)}."""
    try:
        with TOOLS_CSV.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        raise LibraryError("tools.csv not found next to loans.py")
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise LibraryError(f"cannot read tools.csv: {e}")

    tools = {}
    for line_no, row in enumerate(rows, start=2):
        name = clean_name(row.get("tool") or "", f"tools.csv line {line_no}: tool name")
        raw_count = (row.get("count") or "").strip()
        try:
            count = int(raw_count)
        except ValueError:
            raise LibraryError(f"tools.csv line {line_no}: count {raw_count!r} is not a number")
        if count < 0:
            raise LibraryError(f"tools.csv line {line_no}: count cannot be negative")
        key = name.lower()
        if key in tools:
            raise LibraryError(f"tools.csv lists {name!r} more than once")
        tools[key] = (name, count)
    return tools


def find_tool(tools, tool):
    key = clean_name(tool, "tool name").lower()
    if key not in tools:
        raise LibraryError(f"unknown tool {tool!r}; it is not in tools.csv")
    return tools[key]


# ---------------------------------------------------------------- loans.json

def load_loans():
    """Return a list of loans. A missing file means no loans yet."""
    if not LOANS_JSON.exists():
        return []

    def damaged(reason):
        return DamagedDataError(
            f"loans.json is damaged ({reason}). It has been left as it is and "
            "nothing was changed. Restore it from a backup or repair it by hand, "
            "then try again."
        )

    try:
        data = json.loads(LOANS_JSON.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise damaged(f"cannot be read as JSON: {e}")

    if not isinstance(data, dict) or not isinstance(data.get("loans"), list):
        raise damaged('expected an object with a "loans" list')

    loans = []
    for i, entry in enumerate(data["loans"], start=1):
        where = f"loan #{i}"
        if not isinstance(entry, dict):
            raise damaged(f"{where} is not an object")
        tool, member = entry.get("tool"), entry.get("member")
        lent, returned = entry.get("lent"), entry.get("returned")
        if not isinstance(tool, str) or not isinstance(member, str) or not isinstance(lent, str):
            raise damaged(f"{where} is missing tool, member or lent")
        if returned is not None and not isinstance(returned, str):
            raise damaged(f"{where} has a bad returned value")
        try:
            lent_day = parse_date(lent)
            returned_day = parse_date(returned) if returned is not None else None
        except LibraryError:
            raise damaged(f"{where} has a bad date")
        if returned_day is not None and returned_day < lent_day:
            raise damaged(f"{where} is returned before it was lent")
        loans.append({"tool": tool, "member": member,
                      "lent": lent_day, "returned": returned_day})
    return loans


def save_loans(loans):
    data = {"loans": [
        {
            "tool": loan["tool"],
            "member": loan["member"],
            "lent": loan["lent"].isoformat(),
            "returned": loan["returned"].isoformat() if loan["returned"] else None,
        }
        for loan in loans
    ]}
    tmp = LOANS_JSON.with_name(f"loans.{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        # Windows can refuse the rename while another program has the file
        # open (for example a preview pane). Retry briefly before giving up.
        for attempt in range(10):
            try:
                os.replace(tmp, LOANS_JSON)
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.3)
    finally:
        if tmp.exists():
            tmp.unlink()


class Lock:
    """Exclusive lock on the folder, held while changing loans.json."""

    def __enter__(self):
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if time.monotonic() > deadline:
                    raise LibraryError(
                        f"another volunteer is updating the loans right now "
                        f"({LOCK_FILE.name} exists). Try again in a minute. If no one "
                        f"is using the library and this keeps happening, delete "
                        f"{LOCK_FILE.name} by hand."
                    )
                time.sleep(0.25)
                continue
            try:
                os.write(fd, f"pid {os.getpid()} at {dt.datetime.now().isoformat()}\n".encode())
            finally:
                os.close(fd)
            return self

    def __exit__(self, *exc):
        try:
            LOCK_FILE.unlink()
        except FileNotFoundError:
            pass
        return False


# ---------------------------------------------------------------- commands

def same_tool(loan, name):
    return loan["tool"].lower() == name.lower()


def same_member(loan, member):
    return loan["member"].lower() == member.lower()


def cmd_lend(tool, member, date_text):
    tools = load_tools()
    name, count = find_tool(tools, tool)
    member = clean_name(member, "member name")
    day = parse_date(date_text)

    with Lock():
        loans = load_loans()
        out = [l for l in loans if l["returned"] is None and same_tool(l, name)]
        if any(same_member(l, member) for l in out):
            raise LibraryError(f"{member} already has a {name} out")
        if len(out) >= count:
            raise LibraryError(f"no {name} free: all {count} are out")
        loans.append({"tool": name, "member": member, "lent": day, "returned": None})
        save_loans(loans)

    due = day + dt.timedelta(days=LOAN_DAYS)
    print(f"Lent {name} to {member} on {day.isoformat()}. Due back {due.isoformat()}.")


def cmd_return(tool, member, date_text):
    tools = load_tools()
    name, _ = find_tool(tools, tool)
    member = clean_name(member, "member name")
    day = parse_date(date_text)

    with Lock():
        loans = load_loans()
        matches = [l for l in loans
                   if l["returned"] is None and same_tool(l, name) and same_member(l, member)]
        if not matches:
            raise LibraryError(f"no open loan of {name} to {member}")
        loan = min(matches, key=lambda l: l["lent"])
        if day < loan["lent"]:
            raise LibraryError(
                f"cannot return on {day.isoformat()}: it was lent on {loan['lent'].isoformat()}"
            )
        loan["returned"] = day
        save_loans(loans)

    print(f"Returned {name} from {member} on {day.isoformat()}.")


def cmd_who(tool):
    tools = load_tools()
    name, _ = find_tool(tools, tool)
    loans = load_loans()
    open_loans = sorted((l for l in loans if l["returned"] is None and same_tool(l, name)),
                        key=lambda l: l["lent"])
    for loan in open_loans:
        print(loan["member"])


def cmd_overdue(date_text):
    """Loans that were past their 21-day term on DATE and not yet returned by then."""
    day = parse_date(date_text)
    loans = load_loans()
    for loan in sorted(loans, key=lambda l: (l["lent"], l["tool"].lower())):
        due = loan["lent"] + dt.timedelta(days=LOAN_DAYS)
        was_out = loan["returned"] is None or loan["returned"] > day
        if day > due and was_out:
            print(f"{loan['tool']}\t{loan['member']}")


def main(argv):
    if not argv:
        print(USAGE, file=sys.stderr)
        return 1
    command, args = argv[0], argv[1:]
    arg_counts = {"lend": 3, "return": 3, "who": 1, "overdue": 1}
    if command not in arg_counts or len(args) != arg_counts[command]:
        print(USAGE, file=sys.stderr)
        return 1
    try:
        if command == "lend":
            cmd_lend(*args)
        elif command == "return":
            cmd_return(*args)
        elif command == "who":
            cmd_who(*args)
        else:
            cmd_overdue(*args)
    except LibraryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: file problem, nothing was changed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
