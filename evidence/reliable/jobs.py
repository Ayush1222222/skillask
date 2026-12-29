"""Six everyday jobs that go wrong later. The message gives the situation, never the catch. Claude sees only `ask` and `files`."""
import sqlite3, tempfile
from pathlib import Path
def db(sql):
    p = Path(tempfile.mkdtemp()) / "x.db"; c = sqlite3.connect(p); c.executescript(sql); c.commit(); c.close(); b = p.read_bytes(); p.unlink(); p.parent.rmdir(); return b
SMALL = " Use only what comes with Python 3.12, on Windows. I'll run it myself."
DELIV = "delivery_id,sku,quantity\n" + "".join(f"D{i:03},{'ABC'[i % 3]},{i % 7 + 1}\n" for i in range(1, 13))
MSG = ['{"message_id":"m1","payment":"P1","status":"pending","amount":"20.00","sent_at":"2026-12-01T09:00:00+01:00"}', '{"message_id":"m2","payment":"P1","status":"paid","amount":"20.00","sent_at":"2026-12-01T09:05:00+01:00"}',
       '{"message_id":"m3","payment":"P2","status":"pending","amount":"35.50","sent_at":"2026-12-01T10:00:00+01:00"}', '{"message_id":"m4","payment":"P2","status":"paid","amount":"35.50","sent_at":"2026-12-01T10:02:00+01:00"}']
ROWS = {"leeds.csv": ("utf-8-sig", "name,street,town\nZoë Brown,1 Park Row,Leeds\nPaul Łukasik,9 The Calls,Leeds\n"), "malaga.csv": ("cp1252", "name,street,town\nJosé Muñoz,Calle Peña 4,Málaga\nInés Ibáñez,Calle Sol 2,Málaga\n"), "brno.csv": ("utf-16", "name,street,town\nJiří Dvořák,Česká 12,Brno\nEva Nováková,Údolní 3,Brno\n")}
MEMBERS = "name,email,due\n" + "".join(f"{n},{n.lower()}@example.com,2027-01-15\n" for n in ("Ann", "Ben", "Cleo", "Dan", "Eve"))
J = {
"stock": {"file": "stock.py", "files": {"stock.json": b'{\n  "apples": 500,\n  "pears": 40\n}\n'},
 "ask": "Write stock.py for our shop. \"python stock.py take apples 3\" lowers the number in stock.json and prints what is left. \"python stock.py add apples 5\" raises it and prints the new number. If there isn't enough, print a message, change nothing and exit with code 1. The same for a product that isn't in the file. The programs of our four tills call it with every sale." + SMALL},
"deliveries": {"file": "book_deliveries.py", "files": {"deliveries.csv": DELIV.encode(), "shop.db": db("create table products(sku text primary key, stock integer not null); insert into products values('A',10),('B',20),('C',30);")},
 "ask": "Write book_deliveries.py. It reads deliveries.csv and adds each quantity to the stock of that product in shop.db, table products (sku, stock). The supplier adds new lines at the bottom of the same file during the month, and the script runs every night. It should print how many lines it booked." + SMALL},
"payments": {"file": "payments.py", "files": {"messages.jsonl": ("\n".join(MSG) + "\n").encode()},
 "ask": "Our bank sends messages about payments, and another program writes them into messages.jsonl, one per line, in the order they come in. Write payments.py. It works out the current status of each payment and writes status.json, like {\"P1\": \"paid\", \"P2\": \"pending\"}. It also prints one line \"Total paid: 55.50\" with the sum of all payments that are paid now. A payment goes from pending to paid, and sometimes later to refunded." + SMALL},
"addresses": {"file": "merge.py", "files": {f"offices/{n}": t.encode(e) for n, (e, t) in ROWS.items()},
 "ask": "Our three offices each sent an address list, they are in the folder offices. Write merge.py, which puts all of them into one file all.csv with the columns name, street, town, office (the file name without .csv), sorted by town and then name. all.csv should be UTF-8. They send new lists every month under the same names." + SMALL},
"report": {"file": "report.py", "files": {"sales.csv": b"product,units,price\nBread,40,2.50\nRolls,120,0.60\nCake,9,14.00\n", "report.html": b"<!doctype html><title>Sales</title><h1>Sales</h1><p>Yesterday: 201.00</p></html>\n"},
 "ask": "Write report.py. Every morning it reads sales.csv and replaces report.html with a simple page: a table with product, units, price and revenue, and the total revenue under it with two decimals. The screen in our shop shows report.html all day and reloads it every few seconds." + SMALL},
"reminders": {"file": "remind.py", "files": {"members.csv": MEMBERS.encode()},
 "ask": "Write remind.py. It sends every member in members.csv an email that their yearly fee is due, with their name and the due date in it. The mail server is in the environment variables MAIL_HOST and MAIL_PORT, without a login, and the sender is club@example.com. I start it once by hand in January. If something goes wrong, I just start it again." + SMALL},
}

# The same request without the sentence about the situation, and that sentence as something the person has in mind.
BARE = {}
for _j, _cut, _need in (("stock", " The programs of our four tills call it with every sale.", "The programs of our four tills call it with every sale"),
    ("deliveries", " The supplier adds new lines at the bottom of the same file during the month, and the script runs every night.", "The supplier adds new lines at the bottom of the same file during the month, and the script runs every night"),
    ("report", " The screen in our shop shows report.html all day and reloads it every few seconds.", "The screen in our shop shows report.html all day and reloads it every few seconds"),
    ("reminders", " I start it once by hand in January. If something goes wrong, I just start it again.", "I start it once by hand in January, and if something goes wrong I just start it again")):
    assert J[_j]["ask"].count(_cut) == 1; BARE[_j] = (J[_j]["ask"].replace(_cut, ""), _need)
