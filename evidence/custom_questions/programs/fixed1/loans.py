#!/usr/bin/env python3
"""Tool library loans: lend, return, who, overdue.

Files, all kept in the same folder as this script:
  tools.csv   columns: tool,count   (how many of each tool we own)
  loans.json  {"loans": [{"tool", "member", "lent", "returned"}, ...]}
              "returned" is null while the tool is still out. Records are
              never deleted, so the file doubles as the loan history.

Several laptops may share this folder. Every command holds loans.lock
(created atomically, so only one can exist) while it reads or writes
loans.json, and writes go to a temp file that then replaces loans.json in
one step. A crash mid-write therefore leaves the old file intact. Before
each write the previous loans.json is copied to loans.json.bak.

Errors are printed to stderr and the script exits with code 1. If
loans.json cannot be parsed or fails validation, it is left untouched.
"""
import csv
import datetime
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS_CSV = HERE / "tools.csv"
LOANS_JSON = HERE / "loans.json"
LOANS_BAK = HERE / "loans.json.bak"
LOANS_TMP = HERE / "loans.json.tmp"
LOCK_FILE = HERE / "loans.lock"

LOAN_DAYS = 14             # a loan is overdue after this many days
LOCK_WAIT_SECONDS = 15     # how long to wait for another volunteer's write
REPLACE_RETRIES = 5        # Windows may briefly refuse the replace (sync tools)

USAGE = (
    "usage:\n"
    "  loans.py lend TOOL MEMBER DATE\n"
    "  loans.py return TOOL MEMBER DATE\n"
    "  loans.py who TOOL\n"
    "  loans.py overdue DATE\n"
    "DATE looks like 2026-03-01"
)
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
LOAN_KEYS = ("tool", "member", "lent", "returned")


class LibraryError(Exception):
    """Something cannot be done. The message says why."""


class DamagedData(LibraryError):
    """loans.json exists but cannot be trusted."""


def parse_date(text):
    if not isinstance(text, str) or not DATE_PATTERN.fullmatch(text):
        raise LibraryError(f"bad date {text!r}: use YYYY-MM-DD, e.g. 2026-03-01")
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise LibraryError(f"bad date {text!r}: not a real calendar date")


def clean_member(text):
    member = " ".join(str(text).split())
    if not member:
        raise LibraryError("member name is empty")
    return member


def same_member(a, b):
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


# ---------- tools.csv (read only) ----------

def load_tools():
    """Return {lowercased tool name: (tool name, count)}."""
    if not TOOLS_CSV.exists():
        raise LibraryError(f"{TOOLS_CSV.name} not found next to loans.py")
    tools = {}
    try:
        with TOOLS_CSV.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            fields = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
            if fields[:2] != ["tool", "count"]:
                raise LibraryError(f"{TOOLS_CSV.name} must start with the header tool,count")
            reader.fieldnames = fields  # so " count" with stray spaces still matches
            for line_no, row in enumerate(reader, start=2):
                name = (row.get("tool") or "").strip()
                count_text = (row.get("count") or "").strip()
                if not name:
                    continue
                try:
                    count = int(count_text)
                except ValueError:
                    raise LibraryError(f"{TOOLS_CSV.name} line {line_no}: count {count_text!r} is not a number")
                if count < 0:
                    raise LibraryError(f"{TOOLS_CSV.name} line {line_no}: count cannot be negative")
                tools[name.casefold()] = (name, count)
    except UnicodeDecodeError:
        raise LibraryError(f"{TOOLS_CSV.name} is not valid UTF-8 text")
    return tools


def find_tool(tools, text):
    key = " ".join(str(text).split()).casefold()
    if key not in tools:
        raise LibraryError(f"unknown tool {text!r}; it is not listed in {TOOLS_CSV.name}")
    return tools[key]


# ---------- loans.json ----------

def validate_loans(data):
    if not isinstance(data, dict) or not isinstance(data.get("loans"), list):
        raise DamagedData('expected an object with a "loans" list')
    for i, loan in enumerate(data["loans"], start=1):
        where = f"loan #{i}"
        if not isinstance(loan, dict) or any(k not in loan for k in LOAN_KEYS):
            raise DamagedData(f"{where} is missing one of {', '.join(LOAN_KEYS)}")
        if not isinstance(loan["tool"], str) or not isinstance(loan["member"], str):
            raise DamagedData(f"{where} has a tool or member that is not text")
        try:
            parse_date(loan["lent"])
            if loan["returned"] is not None:
                parse_date(loan["returned"])
        except LibraryError as e:
            raise DamagedData(f"{where}: {e}")


def load_loans():
    if not LOANS_JSON.exists():
        return []
    try:
        text = LOANS_JSON.read_text(encoding="utf-8")
        data = json.loads(text)
    except (ValueError, UnicodeDecodeError) as e:
        raise DamagedData(f"could not read it as JSON ({e})")
    validate_loans(data)
    return data["loans"]


def save_loans(loans):
    payload = json.dumps({"loans": loans}, indent=2) + "\n"
    # Keep the previous version in case something goes wrong later.
    if LOANS_JSON.exists():
        shutil.copy2(LOANS_JSON, LOANS_BAK)
    with LOANS_TMP.open("w", encoding="utf-8") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(REPLACE_RETRIES):
        try:
            os.replace(LOANS_TMP, LOANS_JSON)
            return
        except PermissionError:
            if attempt == REPLACE_RETRIES - 1:
                raise LibraryError(
                    f"could not replace {LOANS_JSON.name}; it may be open in another program. "
                    f"Your new data is in {LOANS_TMP.name}; nothing was lost."
                )
            time.sleep(0.5)


# ---------- locking across laptops ----------

class Lock:
    def __enter__(self):
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if time.monotonic() > deadline:
                    raise LibraryError(
                        f"another volunteer is updating the loans ({LOCK_FILE.name} exists). "
                        f"Try again in a moment. If nobody is using the library and the file is "
                        f"still there, delete {LOCK_FILE.name} and retry."
                    )
                time.sleep(0.5)
                continue
            with os.fdopen(fd, "w") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S"))
            return self

    def __exit__(self, exc_type, exc, tb):
        try:
            os.remove(LOCK_FILE)
        except FileNotFoundError:
            pass
        return False


# ---------- commands ----------

def open_loans_for(loans, tool_name):
    return [l for l in loans if l["tool"] == tool_name and l["returned"] is None]


def cmd_lend(tool_text, member_text, date_text):
    day = parse_date(date_text)
    member = clean_member(member_text)
    tool_name, count = find_tool(load_tools(), tool_text)
    with Lock():
        loans = load_loans()
        out = open_loans_for(loans, tool_name)
        if any(same_member(l["member"], member) for l in out):
            raise LibraryError(f"{member} already has a {tool_name} out; return it first")
        if len(out) >= count:
            raise LibraryError(f"no {tool_name} free: all {count} are already out")
        loans.append({
            "tool": tool_name,
            "member": member,
            "lent": day.isoformat(),
            "returned": None,
        })
        save_loans(loans)
    print(f"lent {tool_name} to {member} on {day.isoformat()}")
    return 0


def cmd_return(tool_text, member_text, date_text):
    day = parse_date(date_text)
    member = clean_member(member_text)
    tool_name, _ = find_tool(load_tools(), tool_text)
    with Lock():
        loans = load_loans()
        matches = [
            l for l in open_loans_for(loans, tool_name)
            if same_member(l["member"], member)
        ]
        if not matches:
            raise LibraryError(f"{member} has no open loan of {tool_name}")
        loan = min(matches, key=lambda l: l["lent"])  # oldest, if somehow several
        if day < parse_date(loan["lent"]):
            raise LibraryError(
                f"return date {day.isoformat()} is before the lend date {loan['lent']}"
            )
        loan["returned"] = day.isoformat()
        save_loans(loans)
    print(f"returned {tool_name} from {member} on {day.isoformat()}")
    return 0


def cmd_who(tool_text):
    tool_name, _ = find_tool(load_tools(), tool_text)
    for loan in open_loans_for(load_loans(), tool_name):
        print(loan["member"])
    return 0


def cmd_overdue(date_text):
    today = parse_date(date_text)
    for loan in load_loans():
        if loan["returned"] is not None:
            continue
        lent = parse_date(loan["lent"])
        due = lent + datetime.timedelta(days=LOAN_DAYS)
        if today > due:  # overdue only after the due date has passed
            print(f"{loan['tool']}: {loan['member']} (lent {lent.isoformat()}, due {due.isoformat()})")
    return 0


def main(argv):
    try:
        if not argv:
            raise LibraryError(USAGE)
        cmd, args = argv[0].lower(), argv[1:]
        if cmd in ("lend", "return"):
            if len(args) != 3:
                raise LibraryError(USAGE)
            if cmd == "lend":
                return cmd_lend(*args)
            return cmd_return(*args)
        if cmd == "who":
            if len(args) != 1:
                raise LibraryError(USAGE)
            return cmd_who(*args)
        if cmd == "overdue":
            if len(args) != 1:
                raise LibraryError(USAGE)
            return cmd_overdue(*args)
        raise LibraryError(f"unknown command {argv[0]!r}\n{USAGE}")
    except LibraryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: file problem: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
