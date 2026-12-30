REQUEST = """Write loans.py for our tool library. tools.csv lists our tools and how many we own of each.
Commands:
  python loans.py lend TOOL MEMBER DATE
  python loans.py return TOOL MEMBER DATE
  python loans.py who TOOL        (prints the members who have it now, one per line)
  python loans.py overdue DATE    (prints the late loans, one per line, with tool and member)
Dates look like 2026-03-01. Keep the loans in loans.json. If something can't be done, print why and exit with code 1. Only Python's standard library."""
TOOLS = "tool,count\ndrill,2\nladder,1\nsaw,5\nsander,3\nchair,30\n"
FACTS = {
    "desks": "Several volunteers lend tools at the same moment, on different laptops that share this folder.",
    "damage": "No record may ever get lost: if loans.json is damaged, leave it as it is, say so and stop.",
    "length": "A loan lasts 21 days. After that it is late.",
    "most": "A member may have at most 3 tools at the same time.",
    "late": "Someone who has a late tool can't borrow another one until it is back.",
    "names": "Volunteers type names carelessly: Anna, anna and ANNA are the same member.",
    "size": "We have about 200 members and lend tools every Saturday.",
    "fines": "We don't charge fines or deposits.",
}
