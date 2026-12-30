---
id: booking-system
name: Booking System
description: Build booking, appointment, reservation, rental or lending systems with free slots, limits, cancellation and reminders. Use when people reserve a time, a place, a room or a thing.
kind: skill
triggers_positive:
  - build an appointment booking system
  - let customers reserve a table
  - hotel room reservation website
  - schedule lessons with free time slots
  - rent out equipment by the day
  - two people booked the same slot
triggers_negative:
  - Do NOT route here if products are sold and shipped (that is an online shop).
  - Do NOT route here if the task is a scheduled job or cron script.
file_signals: []
verification_rules:
  - id: naive-now
    type: regex
    pattern: |-
      \bdatetime\.(?:utcnow\(\)|now\(\))
    files: ["*.py"]
    message: A time without a zone moves bookings by hours. Use datetime.now(timezone.utc).
    severity: error
    bad_example: 'start = datetime.now()'
    good_example: 'start = datetime.now(timezone.utc)'
---
# Booking System

The one thing that must never happen is the same slot given to two people. Everything else is comfort.

## Rules first
Write these down as settings with a sensible value, and show them to the owner: opening hours and closed days, length of a booking, gap between two, how far ahead one can book, how many one person may hold, until when cancelling is free, and what happens to someone who is late.

## Data
- `resource` (doctor, room, table, tool), `booking` with start, end, person and state: `held`, `confirmed`, `cancelled`, `done`, `no_show`.
- Store times in UTC, plus the time zone of the place. Work out opening hours in the zone of the place, so that they survive the change to summer time.
- An end is not included: 10:00 to 11:00 and 11:00 to 12:00 don't overlap.
- Never delete a booking. Cancel it, and keep who did it and when.

## No double bookings
Let the database refuse them, not a check in the code before saving. In PostgreSQL use an exclusion constraint on resource and time range, limited to active states. With fixed slots, a unique index on resource and start is enough. In SQLite, begin an immediate transaction, look for an overlap, then insert. The loser gets a friendly message and the next free slots, and keeps what they typed. Check limits per person inside the same transaction.

## The path
1. Choose what, then the day, then a free time. Show only what is really free, in the zone of the place, and say which zone.
2. Name and one way to reach the person. No account unless told otherwise.
3. Confirmation on the page and by message, with a calendar file and a private link to move or cancel.

The link holds a long random code, not a counting number. Moving a booking takes the new slot and frees the old one in one step.

## For the owner
A day and a week view, booking by phone for someone else, blocking time off, and a list of cancellations. Blocking time shows which bookings it hits and never drops them silently.

## Reminders
Save each reminder as a row with a due time and a sent time, and let a repeating job send what is due. After a stop it catches up, and nobody gets the same reminder twice. A cancelled booking sends none.

## Check it
- Ten people ask for the same slot at once: exactly one gets it.
- Bookings that touch are allowed, and those that overlap by a minute are not.
- A booking across the change to summer time has the right length.
- Cancelling twice changes nothing the second time, and the slot can be booked again.
- One person can't see another's name or details.
