"""The three requests. `ideas` is the held-back one."""
TAIL = """

Write two files.
- server.py uses only Python's standard library and starts with `python server.py`. It listens on 127.0.0.1 at the port in the environment variable PORT (default 8000), keeps its data in a SQLite file at the path in DB_PATH (default data.db), and serves index.html at /. All API answers are JSON. Missing, wrong or badly formed values get status 400, unknown ids get 404, and every error looks like {"error": "what went wrong"}. Everything is still there after a restart.
- index.html is the whole page with its CSS and JavaScript inside, and it uses the API. Nothing is loaded from outside except, if you want them, fonts from Google Fonts. No pictures are supplied.

If the server refuses something or can't be reached, the page says so in the message area and keeps what was typed.

You can't run commands or open a browser, and nobody can answer questions, so make the choices yourself and write both finished files now."""
BRIEFS = {
"supper": """Build a working website with a small server for Fig & Flame, a supper club in Bristol. People see the coming suppers and book seats.

Suppers to start with (id, name, price per person, seats left): thai, Thai Night, £38, 6; sicily, Sicilian Sunday, £44, 4; smoke, Smokehouse, £52, 0.

- GET /api/suppers gives a list of {"id", "name", "price", "left"}, with price in whole pounds.
- POST /api/bookings takes {"supper", "name", "email", "people"}, where people is a whole number from 1 to 6. It answers 201 with {"ref", "total"}, or 409 when there aren't enough seats. Groups of 4 or more get 10% off, and total is a number of pounds such as 136.8. Seats must never be oversold, even when many people book at the same moment.
- DELETE /api/bookings/<ref> cancels a booking, answers 200 and gives the seats back. Cancelling it again answers 404.

On the page: choose a supper (a full one can't be chosen and says so), set the number of people, see the total change at once, enter name and email, and book. Afterwards show the reference and a cancel button, and update the seats left without reloading.

So that our test script can find things, use these data-test attributes: pick-thai, pick-sicily, pick-smoke (the buttons that choose a supper), left-thai, left-sicily, left-smoke (only the number), people (a number input), total (such as £136.80), name, email, book, ref (only the reference), cancel, message.""",
"tools": """Build a working website with a small server for Borrow Street, a neighbourhood tool library in Leeds. Members see which tools are in, borrow them and bring them back.

Tools to start with, in this order: Cordless drill, Extension ladder, Tile cutter, Hedge trimmer. All are in.

- GET /api/tools gives a list of {"id", "name", "borrower"}, where borrower is null when the tool is in.
- POST /api/tools takes {"name"}, adds a tool and answers 201 with it. Names are 1 to 60 characters after trimming spaces. A name that already exists, ignoring capitals, answers 409.
- POST /api/tools/<id>/borrow takes {"who"} (1 to 40 characters after trimming) and answers 200 with the tool, or 409 if it is already out. When many people ask for one tool at the same moment, exactly one gets it.
- POST /api/tools/<id>/return answers 200 with the tool, or 409 if it is already in.

On the page: a field for the member's name, a search box that filters the tools as you type (ignoring capitals), a list that shows each tool as in or out and with whom, a button to borrow or return it, a count of tools that are in, and a small form to add a tool. Everything updates without reloading.

So that our test script can find things, use these data-test attributes: who, search, tool (each tool in the list), and inside each tool: tool-name, status, and borrow or return (only the button that applies); in-count (only the number), new-name, add, message.""",
"ideas": """Build a working website with a small server for Millbrook Voices, a village ideas board in Kent. Neighbours suggest ideas and vote for them.

Ideas to start with: Bench by the pond with 2 votes, Repair the footbridge with 5 votes, Saturday film night with 0 votes.

- GET /api/ideas gives a list of {"id", "title", "votes", "done"}, most votes first, and with equal votes the older idea first.
- POST /api/ideas takes {"title"} (3 to 80 characters after trimming spaces), and answers 201 with the idea. A title that already exists, ignoring capitals, answers 409.
- POST /api/ideas/<id>/vote takes {"voter"} (1 to 40 characters after trimming) and answers 200 with the idea. Each voter, ignoring capitals, can vote once per idea; a second vote answers 409, even when both arrive at the same moment. An idea that is done answers 409.
- POST /api/ideas/<id>/done marks an idea as done and answers 200 with it. Doing it again changes nothing and also answers 200.

On the page: a field for the neighbour's name, a form to suggest an idea, and the list in the order above with a vote button and a done button for each. Done ideas look different and can't be voted for. Everything updates without reloading.

So that our test script can find things, use these data-test attributes: voter, title, add, idea (each idea in the list), and inside each idea: idea-title, votes (only the number), vote (disabled when done), done; message.""",
}
BRIEFS = {k: v + TAIL for k, v in BRIEFS.items()}
