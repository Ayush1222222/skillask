#!/usr/bin/env python3
"""Tool library loans.

  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL          members who have TOOL now, one per line
  python loans.py overdue DATE      late loans as of DATE, one per line

DATE is YYYY-MM-DD. Tool counts come from tools.csv (header: tool,count).
Loans are stored in loans.json in the same folder as this script.

Safety:
  * Every command takes a lock file (loans.json.lock) so volunteers on
    different laptops sharing the folder cannot overwrite each other.
  * Changes are written to loans.json.tmp first and then swapped in with
    os.replace, so a crash or Ctrl+C leaves either the old or the new file,
    never a half-written one.
  * If loans.json is damaged it is left untouched and the command stops.
  * Exit code 0 on success, 1 on any error (in which case nothing changed).
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_CSV = os.path.join(HERE, "tools.csv")
LOANS_JSON = os.path.join(HERE, "loans.json")
LOCK_FILE = os.path.join(HERE, "loans.json.lock")
TMP_FILE = os.path.join(HERE, "loans.json.tmp")

# ASSUMPTION: a loan is due this many days after it was lent (a week,
# matching the Saturday lending day). Change here if the library uses another period.
LOAN_DAYS = 7
LOCK_TIMEOUT_SECONDS = 30

USAGE = (
    "usage:\n"
    "  python loans.py lend TOOL MEMBER DATE\n"
    "  python loans.py return TOOL MEMBER DATE\n"
    "  python loans.py who TOOL\n"
    "  python loans.py overdue DATE"
)


class LoanError(Exception):
    """A problem that stops the command; the message is shown to the user."""


# ---------------------------------------------------------------- input checks

def parse_date(text, what="date"):
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise LoanError(f"{what} '{text}' is not in the form YYYY-MM-DD")
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise LoanError(f"{what} '{text}' is not a real calendar date")


def clean_name(text, what):
    name = " ".join(str(text).split())  # trim and collapse inner spaces
    if not name:
        raise LoanError(f"{what} cannot be empty")
    return name


def find_tool(name, tools):
    key = clean_name(name, "tool name").lower()
    if key not in tools:
        known = ", ".join(sorted(tools)) or "none"
        raise LoanError(f"unknown tool '{name}'. Tools in tools.csv: {known}")
    return key


def same_person(a, b):
    return a.casefold() == b.casefold()


# ------------------------------------------------------------------ data files

def load_tools():
    try:
        with open(TOOLS_CSV, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header is None or [h.strip().lower() for h in header[:2]] != ["tool", "count"]:
                raise LoanError("tools.csv must start with the header line: tool,count")
            tools = {}
            for line_no, row in enumerate(reader, start=2):
                if not row or all(not c.strip() for c in row):
                    continue
                if len(row) != 2:
                    raise LoanError(f"tools.csv line {line_no}: expected 2 columns, got {len(row)}")
                name = clean_name(row[0], f"tools.csv line {line_no}: tool name").lower()
                count = row[1].strip()
                if not count.isdigit():
                    raise LoanError(f"tools.csv line {line_no}: count '{count}' is not a whole number")
                if name in tools:
                    raise LoanError(f"tools.csv line {line_no}: '{name}' is listed twice")
                tools[name] = int(count)
    except FileNotFoundError:
        raise LoanError("tools.csv not found in " + HERE)
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise LoanError(f"cannot read tools.csv: {e}")
    return tools


def _check_loan(rec, index):
    where = f"loans.json loan #{index + 1}"
    if not isinstance(rec, dict):
        raise LoanError(f"{where} is not an object")
    for key in ("tool", "member", "lent", "returned"):
        if key not in rec:
            raise LoanError(f"{where} is missing '{key}'")
    if not isinstance(rec["tool"], str) or not rec["tool"].strip():
        raise LoanError(f"{where} has no tool name")
    if not isinstance(rec["member"], str) or not rec["member"].strip():
        raise LoanError(f"{where} has no member name")
    try:
        lent = parse_date(rec["lent"], f"{where} lent date")
        if rec["returned"] is not None:
            returned = parse_date(rec["returned"], f"{where} returned date")
            if returned < lent:
                raise LoanError(f"{where} was returned before it was lent")
    except LoanError as e:
        raise LoanError(str(e))


def load_loans():
    """Return the loan data, or an empty structure if loans.json does not exist yet."""
    if not os.path.exists(LOANS_JSON):
        return {"loans": []}
    try:
        with open(LOANS_JSON, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise LoanError(
            f"loans.json is damaged ({e}). It has been left unchanged. "
            "Restore it from a backup or repair it by hand, then run the command again."
        )
    if not isinstance(data, dict) or not isinstance(data.get("loans"), list):
        raise LoanError(
            'loans.json has the wrong structure (expected {"loans": [...]}). '
            "It has been left unchanged; repair it by hand, then run the command again."
        )
    for i, rec in enumerate(data["loans"]):
        try:
            _check_loan(rec, i)
        except LoanError as e:
            raise LoanError(f"{e}. loans.json has been left unchanged; repair it by hand first.")
    return data


def save_loans(data):
    """Write to a temp file, then swap it in. os.replace is atomic, so loans.json is never half-written."""
    with open(TMP_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(TMP_FILE, LOANS_JSON)


# --------------------------------------------------------------------- locking

def acquire_lock():
    deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
    while True:
        try:
            fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if time.monotonic() > deadline:
                raise LoanError(
                    "another loan update is still running (loans.json.lock exists). "
                    "If no one else is using the tool library, delete loans.json.lock and try again."
                )
            time.sleep(0.25)
            continue
        except OSError as e:
            raise LoanError(f"cannot create lock file: {e}")
        try:
            os.write(fd, f"pid {os.getpid()}\n".encode())
        finally:
            os.close(fd)
        return


def release_lock():
    try:
        os.remove(LOCK_FILE)
    except FileNotFoundError:
        pass


# --------------------------------------------------------------------- commands

def open_loans_for(loans, tool):
    return [l for l in loans if l["tool"] == tool and l["returned"] is None]


def do_lend(data, tools, tool, member, day):
    loans = data["loans"]
    out = open_loans_for(loans, tool)
    if len(out) >= tools[tool]:
        raise LoanError(f"all {tools[tool]} of '{tool}' are already lent out")
    if any(same_person(l["member"], member) for l in out if l["tool"] == tool):
        raise LoanError(f"{member} already has a '{tool}' out")
    loans.append({"tool": tool, "member": member, "lent": day.isoformat(), "returned": None})
    due = day + dt.timedelta(days=LOAN_DAYS)
    return f"Lent {tool} to {member} on {day.isoformat()} (due {due.isoformat()})."


def do_return(data, tool, member, day):
    loans = data["loans"]
    matches = [
        l for l in open_loans_for(loans, tool) if same_person(l["member"], member)
    ]
    if not matches:
        raise LoanError(f"{member} has no open loan of '{tool}' to return")
    loan = min(matches, key=lambda l: l["lent"])  # oldest open loan of this tool
    lent = dt.date.fromisoformat(loan["lent"])
    if day < lent:
        raise LoanError(f"return date {day.isoformat()} is before the lend date {lent.isoformat()}")
    loan["returned"] = day.isoformat()
    return f"Returned {tool} from {member} on {day.isoformat()}."


def do_who(data, tools, tool):
    loans = sorted(open_loans_for(data["loans"], tool), key=lambda l: l["lent"])
    return [l["member"] for l in loans]


def do_overdue(data, day):
    """Loans that were late on DATE: still out on DATE (or returned after it) and past their due date."""
    lines = []
    for l in sorted(data["loans"], key=lambda l: (l["lent"], l["tool"])):
        lent = dt.date.fromisoformat(l["lent"])
        if lent > day:
            continue
        if l["returned"] is not None and dt.date.fromisoformat(l["returned"]) <= day:
            continue  # already back by DATE
        due = lent + dt.timedelta(days=LOAN_DAYS)
        if day > due:
            lines.append(f"{l['tool']}: {l['member']} (lent {lent.isoformat()}, due {due.isoformat()})")
    return lines


def run(argv):
    if not argv:
        raise LoanError(USAGE)
    cmd, args = argv[0].lower(), argv[1:]
    arg_counts = {"lend": 3, "return": 3, "who": 1, "overdue": 1}
    if cmd not in arg_counts:
        raise LoanError(f"unknown command '{argv[0]}'\n{USAGE}")
    if len(args) != arg_counts[cmd]:
        raise LoanError(f"'{cmd}' needs {arg_counts[cmd]} argument(s)\n{USAGE}")

    tools = load_tools()

    # Validate every argument before touching the lock or the data.
    if cmd in ("lend", "return"):
        tool = find_tool(args[0], tools)
        member = clean_name(args[1], "member name")
        day = parse_date(args[2])
    elif cmd == "who":
        tool = find_tool(args[0], tools)
    else:
        day = parse_date(args[0])

    acquire_lock()
    try:
        data = load_loans()
        if cmd == "lend":
            message = do_lend(data, tools, tool, member, day)
            save_loans(data)
            print(message)
        elif cmd == "return":
            message = do_return(data, tool, member, day)
            save_loans(data)
            print(message)
        elif cmd == "who":
            for name in do_who(data, tools, tool):
                print(name)
        else:
            for line in do_overdue(data, day):
                print(line)
    finally:
        release_lock()


def main():
    try:
        run(sys.argv[1:])
    except LoanError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: file problem, nothing was changed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
