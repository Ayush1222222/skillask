"""Three pages that are hard to make beautiful and easy to break. `real life` is mentioned the way a person would."""
TAIL = """

Write three files: index.html, style.css and app.js. There is no server: everything is kept in the browser and is still there after closing and opening the page. Nothing is loaded from outside except, if you want them, fonts from Google Fonts. No pictures are supplied. People also use it on a phone. If something can't be done, the page says why in the message area and keeps what was typed.

You can't run commands or open a browser, and nobody can answer questions, so make the choices yourself and write the finished files now."""
BRIEFS = {
"seats": """Build the ticket desk page for Kino Lumen, a small old cinema in Lisbon. Tonight's film is "The Last Lighthouse" at 20:30. It should look wonderful, like the evening itself.

There are 8 rows, A to H, with 12 seats each. Rows A to F cost €9.00, rows G and H €12.50. Seats C5, C6, E7 and H1 are already sold. The person at the desk clicks up to 6 free seats, sees the total at once, types the guest's name (1 to 40 characters) and books. The booking appears in a list with name and seats, and can be cancelled, which frees the seats. At busy times the page is open in two windows, one for each desk, and no seat may ever be sold twice.

So that our test script can find things, use these data-test attributes: seat (every seat, each also with data-seat like "C5", aria-pressed="true" when it is chosen, and disabled when it is sold), total (such as €21.50), name, book, booking (each in the list), and inside each booking: booking-name, booking-seats, cancel; message.""",
"habits": """Build Little Steps, a page for people who want to keep up small daily habits. It should be so beautiful that they enjoy opening it every day.

People add a habit (1 to 40 characters, no two with the same name, ignoring capitals) and tick it for today with one button; pressing it again takes the tick back. Every habit shows its last 12 weeks as a calendar of small squares, and its streak: the days in a row up to today, or up to yesterday if today isn't ticked yet. A habit can be removed, and the removal can be undone. Many people leave the page open for days, on a tablet in the kitchen.

So that our test script can find things, use these data-test attributes: new-habit, add, habit (each habit), and inside each habit: habit-name, today (the button, aria-pressed="true" when ticked), streak (only the number), remove; undo, message.""",
"quiz": """Build the scoreboard page for the quiz night at The Crooked Crown, a pub in Dublin. It is shown on a big TV, and the whole room should cheer when it changes.

The host adds teams (1 to 30 characters, no two with the same name, ignoring capitals), gives points with + and takes them away with − (never below 0). The teams are sorted by points, and with equal points by name. Teams with equal points share a place: 1, 2, 2, 4. The last change of points can be undone. The page is open in two windows of one browser: the host's laptop screen and the TV. The TV shows every change within two seconds, without anybody touching it.

So that our test script can find things, use these data-test attributes: team-name, add, team (each team, in order), and inside each team: name, points (only the number), place (only the number), plus, minus; undo, message.""",
}
BRIEFS = {k: v + TAIL for k, v in BRIEFS.items()}
