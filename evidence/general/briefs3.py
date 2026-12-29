"""Three requests, written the way a person would ask. They do not list what can go wrong."""
END = "\n\nUse only Python's standard library, and don't start other programs from it. You can't run anything and nobody can answer questions, so make the choices yourself and write the finished file now."
BRIEFS = {
"data": """I run a small pottery shop. Every week I download our orders as a CSV file, and I need a script that cleans it up and tells me how we did. orders.csv in this folder is part of last week's file.

Write clean.py. I'll run it like this: python clean.py orders.csv clean.csv

- clean.csv has the same columns as the download, with one line per order, dates written like 2026-12-03, and price as a plain number such as 18.50. Our dates are British, so 03/12/2026 is the 3rd of December.
- On the screen it shows a summary I can read at a glance: how many orders, total sales (quantity times price), sales for each item, and our three best customers.""" + END,
"cli": """I want to keep track of what I spend from the terminal, on Windows. Write spend.py.

- python spend.py add 4.50 food "coffee with Sam" saves what I spent, the category and a note. The note can be left out.
- python spend.py list shows everything I've saved, each with a number.
- python spend.py remove 2 removes the one with that number.
- python spend.py total shows the total and the total for each category.

Keep the data in the file named by the environment variable SPEND_FILE, or spend.json in the current folder if that isn't set.""" + END,
"readme": """Write README.md for tally.py, the small program in this folder, so that somebody who has never seen it can start using it and find every option. NOTES.txt has some notes a colleague made, and sample.txt is there to try it on.

You can read the files but you can't run anything, and nobody can answer questions, so make the choices yourself and write the finished README.md now. Change nothing else.""",
}
SKILL = {"data": "data-pipeline-quality", "cli": "cli-tool-design", "readme": "technical-docs-writer"}
FILE = {"data": "clean.py", "cli": "spend.py", "readme": "README.md"}
