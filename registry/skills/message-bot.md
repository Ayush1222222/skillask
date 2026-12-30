---
id: message-bot
name: Message Bot
description: Build bots for Telegram, Discord, Slack or WhatsApp that answer commands, send reminders or post updates. Use when making or fixing a chat bot that runs all day and sends messages.
kind: skill
triggers_positive:
  - build a telegram bot
  - make a discord bot for my server
  - a bot that reminds me of things
  - slack bot that posts a daily summary
  - my bot sends the same message twice
  - whatsapp bot that answers customers
triggers_negative:
  - Do NOT route here if people chat with each other in an app of their own.
  - Do NOT route here if the task is only to choose or tune a language model.
file_signals: []
verification_rules:
  - id: token-in-code
    type: regex
    pattern: |-
      ["'][0-9]{8,10}:[A-Za-z0-9_-]{35}["']
    files: ["*.py", "*.js", "*.ts"]
    message: A bot token is in the code. Read it from the environment and have the owner replace this one.
    severity: error
    bad_example: 'TOKEN = "123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"'
    good_example: 'TOKEN = os.environ["BOT_TOKEN"]'
---
# Message Bot

A bot is a program that runs for months while nobody watches. Restarts, lost connections and repeated deliveries are normal, so plan for them.

## Start
- Use the platform's official or best maintained library, and check its current version and docs first. These interfaces change often.
- The token comes from the environment. The owner creates the bot and puts the token there: never ask for it in the chat, and never print it.
- Ask the platform only for the permissions that the commands need.
- Polling is enough for one small bot. A webhook needs a public address and must check the platform's signature or secret.

## Commands
- `/start` and `/help` say in two lines what the bot does, with one example each.
- Accept what people really type, such as "tomorrow 9am", then repeat what you understood: "Rent, 1 March, 09:00. Right?"
- Answer unknown input with the nearest command. A bot that stays silent looks broken.
- Decide who may use it. A private bot checks the sender's id against a list, on every command and button.

## Reminders and scheduled posts
Keep them in a small database, not in memory: text, chat, due time in UTC, the person's time zone, repeat rule, and when it was sent. A loop picks up what is due. For each one, mark it as being sent, send it, then mark it as sent. After a restart, send what was missed and say that it's late. For a repeating one, work out the next date from the plan and not from the time it was sent. The 31st in a short month means the last day, unless the person wants something else.

## When something goes wrong
- Too many messages: wait as long as the platform says, then go on. Spread messages to many chats.
- A person blocked the bot: stop writing to them, and don't try again.
- One failing message must not stop the loop. Log what and where, without private text.
- The same update can arrive twice. Remember the last update id and skip what was handled.

## Running it
Give one command to start, a service or container that restarts it, and a line in the log when it's connected. Say plainly that a bot on a laptop sleeps when the laptop does. Back up the database file.

## Check it
- Stop it, let a reminder become due, start it again: it arrives once.
- Two people in different zones set 9am: each gets it at their own 9am.
- A stranger's command gets a refusal and changes nothing.
- A very long text, an emoji and an empty message don't break it.
