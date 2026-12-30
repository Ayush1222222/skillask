# The question skill

What people forget to say, for each kind of job. SkillAsk's own model gets the list for the job it recognised and adapts it to the request. In the MCP server your coding agent gets the same list. It is a guide for asking, not a form to fill in: skip what the request already says, and use the request's own words.

Each job has `about` (what belongs to it), `find` (words for a skill that helps) and its questions, most important first, with answers to choose from.

## shop
about: online shop, e-commerce, store, marketplace, selling products, cart, checkout
find: online shop product catalog cart checkout payment stock
- Two customers want the last piece at the same moment. Who gets it? | Whoever pays first | It's held for a few minutes once it's in the cart | Both can order, I restock
- How do customers pay? | Card or wallet online | Cash on delivery | Bank transfer, I confirm by hand | No payment yet, only orders
- What are you selling, and does it come in versions? | One kind, no versions | Sizes and colours, each with its own stock | Digital files | Made to order
- Who adds products and handles the orders? | Only me | Me and a few staff | Many sellers, each their own
- What happens when an order goes wrong or is sent back? | The customer cancels it themselves | I approve every return | No returns
- How is it delivered, and what does that cost? | One fixed price | Depends on weight or place | Free above an amount | Pick-up only
- Must people make an account to buy? | No, guests can buy | Yes | Their choice

## booking
about: bookings, appointments, reservations, scheduling, calendar, rental, lending, tickets
find: booking appointment reservation calendar scheduling availability
- Two people book the same slot at the same moment. What should happen? | The first one gets it, the other sees it's gone | A waiting list | I decide by hand
- How long is one booking, and is there a gap between two? | Always the same length | Depends on the service | The customer chooses
- How many may one person have at once? | One | A few, with a limit | No limit
- Until when can someone cancel or move it? | Any time | Until the day before | Only by contacting me
- What happens if someone doesn't come or is late? | Nothing | They get a reminder first | They can't book again for a while
- Who may see all bookings? | Only me | All staff | Everyone sees what is free, not who booked

## stock
about: stock, inventory, warehouse, counting items, point of sale, till
find: inventory stock counting transactions database
- Can two people change the same item at the same moment? | Yes, several tills or phones | No, one person at a time
- What if more is sold than there is? | Stop the sale | Allow it and show a warning | Allow it, I correct later
- What should happen when stock runs low? | Show it in a list | Send me a message | Nothing
- Do you need to see who changed what, and when? | Yes, every change | Only the current number
- How do wrong entries get fixed? | Undo the last one | A correction with a reason | Edit the number directly

## website
about: website, landing page, homepage, portfolio, page for a business, blog, restaurant or gym site
find: landing page website design frontend
- What should a visitor do before leaving? | Contact me | Buy or book | Read and trust me | Sign up
- How should it look? | Bold and loud | Calm and simple | Dark and technical | Like a site I'll show you
- Do you have the texts and pictures? | Yes, all of them | Some, fill the gaps with clear placeholders | Nothing yet, write it for me
- Who changes the content later? | I do, without code | A developer | It hardly ever changes
- Where do messages from the form go? | To my email | Into a list I can open | No form

## dashboard
about: dashboard, charts, reports, analytics, statistics, admin panel
find: dashboard charts metrics data visualization
- Which decision should it help you make? | Whether today is going well | Where money is lost | What to do next | It's for showing to others
- Where do the numbers come from? | A file I upload | A database | Another service | I type them in
- How fresh must they be? | Live | Once a day | Only when I open it
- What should it do when data is missing or wrong? | Show a clear gap | Use the last known value | Stop and tell me
- Who may see it? | Only me | My team, all the same | Each person only their part

## accounts
about: login, sign up, accounts, passwords, roles, permissions, Google login
find: authentication login session oauth access control
- Who may create an account? | Anyone | Only people I invite | Only people from my company
- How do they sign in? | Email and password | Google or similar | A link by email
- What may different people do? | Everyone the same | Admin and normal users | Several roles
- What if someone forgets the password or loses the phone? | Reset by email | An admin helps | Both
- What should happen after many wrong tries? | Wait a few minutes | Lock it and send an email | Nothing special

## chat
about: chat app, messaging, comments, live updates, notifications, multiplayer
find: real-time websocket messaging chat
- Who talks to whom? | Two people | Groups | Everyone in one room | Customers with staff
- What happens to messages while someone is offline? | They get them later | They get a notification | They're gone
- How long are messages kept? | Forever | A set time | Not at all
- Can a message be changed or deleted? | Yes, by its writer | Only by a moderator | No
- What about spam or abuse? | Block and report | A moderator removes it | Not needed, we know each other

## bot
about: bot, Telegram, Discord, WhatsApp, Slack, reminder, assistant that sends messages
find: bot messaging api scheduled reminder automation
- Who uses the bot? | Only me | A group | Anyone who finds it
- What if it was off when a message was due? | Send it late | Skip it | Send it late and say so
- May the same message ever arrive twice? | Never | Rather twice than not at all
- Where will it run? | On my computer | On a server, all day | I don't know, suggest something
- Which time zone counts? | Mine | Each person's own

## automation
about: script, automation, scheduled job, sending emails, renaming files, sync, cron
find: automation script scheduling error handling idempotent
- What happens if it stops halfway and you run it again? | It carries on where it stopped | It starts over safely | I check by hand
- May it change or delete the originals? | Never, work on copies | Yes, with a backup first | Yes
- How should it tell you that something failed? | A message to me | A log file | Stop loudly on the screen
- What should it do with one bad entry? | Skip it and list it | Stop everything | Ask me
- Should it show what it would do before doing it? | Yes, a trial run first | No, just do it

## scraper
about: scraping, crawling, collecting prices or data from websites, monitoring pages
find: web scraping crawler data extraction
- Which pages, and may they be collected? | A few pages, the site allows it | Many pages, the site allows it | I'm not sure, check the rules first
- What should it do when the page changes or blocks you? | Stop and tell me | Try later | Keep the last good data
- Where should the data go? | A spreadsheet file | A database | A message when something changes
- What counts as new or changed? | Any difference | Only the price or one field | New entries only
- How often should it look? | Once | Every day | Every few minutes

## data
about: CSV, Excel, spreadsheet, data cleaning, import, export, pipeline, merging lists
find: data pipeline csv validation cleaning
- What should happen with rows that are broken or incomplete? | Keep them in a separate list | Leave them out | Stop and show me
- When are two entries the same? | Same email or number | Same name | Only if everything is equal
- How big is it, and will it grow? | A few hundred rows | Many thousands | Millions
- Will it run again with new files? | Once only | Every week or month | All the time
- How are dates, decimals and money written? | Day first, comma for decimals | Month first, point for decimals | Mixed, find out

## api
about: API, backend, server, REST, GraphQL, microservice, webhook, integration
find: api backend design validation authentication
- Who will call it? | Only my own app | Partners with a key | Anyone
- What if the same request arrives twice? | It must count once | Both count | It can't happen
- What should the caller get when something is wrong? | A clear reason for each field | One short message | As little as possible, for safety
- What may each caller see? | Only their own data | Everything | Depends on the role
- How busy will it be? | A few calls a minute | Many per second | Sudden peaks

## database
about: database, SQL, tables, schema, migration, moving from one database to another
find: database schema migration sql postgres
- Can it be offline while you change it? | Yes, for some hours | A few minutes | Never
- How do you get back if it goes wrong? | A backup I have already | Make one first | It must be possible to undo each step
- How much data is there? | Small | Several gigabytes | Very much
- Which programs use it at the same time? | One | Several | I don't know, find out
- How do we prove that nothing was lost? | Count and compare every table | Check samples | The app's tests pass

## app
about: mobile app, Android, iPhone, Flutter, React Native, desktop app, tracker app
find: mobile app android ios flutter react native
- Must it work without internet? | Yes, fully | It can show old data | No
- Which devices? | Android | iPhone | Both | Computers too
- What happens to the data when the phone is lost or changed? | It's saved in an account | I can export it | It may be lost
- Does it need to remind people? | Yes, at times they choose | Only for important things | No
- Is it for you or for a store? | Only me | A few people I know | Public in the app stores

## game
about: game, puzzle, quiz, multiplayer game, leaderboard
find: game development browser canvas physics
- What makes a player lose or win? | Time runs out | One mistake ends it | A score to beat | Reaching the end
- How is it played? | Keyboard | Touch on a phone | Both | Mouse
- What should make it harder over time? | Speed | More obstacles | New levels | It stays the same
- What is remembered after closing? | The best score | Everything, carry on later | Nothing
- How should it look and sound? | Retro pixels | Clean and modern | Funny and loud

## ai
about: AI feature, chatbot with a language model, RAG, document questions, image recognition, recommendations
find: llm rag prompt evaluation ai agent
- What must it never do? | Invent facts | Give medical, legal or money advice | Share private data
- What should it do when it doesn't know? | Say so | Pass it to a person | Give its best guess, marked as one
- What may it read? | Only documents I give it | The internet | A customer's data
- Who checks the answers? | A person, each one | Samples | Nobody
- What may one answer cost and how long may it take? | Fast and cheap | Slow is fine if it's right

## bug
about: bug, error, crash, broken, fails, wrong result, does not work, 500
find: debugging root cause error handling regression test
- When does it happen? | Every time | Only sometimes | Only when several people use it | Since a certain change
- What should happen instead? | It worked before, like that | It should refuse with a clear message | I'll describe it
- What is the damage so far? | None, just annoying | Wrong data was saved | People can't work
- What must not change while fixing it? | What users see | Saved data | Names and formats other code uses | Nothing, change what you need
- How do we know that it's fixed? | A test that fails now and passes after | I try it myself | No new errors for a while

## speed
about: slow, performance, optimize, memory leak, loading time, timeouts
find: performance profiling optimization
- What exactly feels slow? | The first opening | One action or page | Everything when it's busy | It gets worse over time
- How fast is fast enough? | It feels instant | Under a few seconds | Just clearly better
- What may be given up for speed? | Data can be a little old | More memory or a bigger server | Nothing
- Where did you see it? | On my computer | On the real site with real data | A user told me
- What must stay exactly the same? | The results | The look | Names other code uses | Nothing

## tests
about: writing tests, test coverage, unit test, end-to-end test, flaky tests
find: testing unit test end-to-end react python
- Which mistake would hurt most? | Wrong money or numbers | Lost data | People can't finish | Private data shown
- What should the tests touch? | Single functions | The whole path like a user | Both
- May the code be changed to test it better? | Yes | Only small things | No
- What about outside services? | Pretend ones | Real test accounts | There are none
- When should they run? | By hand | On every change | Before a release

## change
about: refactor, clean up, restructure, redesign, upgrade, convert, rename, improve existing code
find: refactoring code review migration
- What must stay exactly as it is? | What users see and do | Saved data and files | Names other code uses | Nothing
- What bothers you most about it now? | Hard to change | Looks old | Breaks often | Too slow
- In one go or in small steps? | Small steps I can check | All at once
- How should it be proven that nothing broke? | The tests that exist | New tests first | I'll check it myself
- What is not part of this? | Only this file or page | The whole project may change

## deploy
about: deployment, hosting, Docker, CI, servers, cloud, monitoring, backups
find: docker deployment ci cloud
- How long may it be down for an update? | Not at all | A minute | An hour at night
- What if the new version is bad? | Go back automatically | I go back with one command | Fix it forward
- Where are the passwords and keys? | Already in a safe place | In the code, move them out | There are none
- How many people use it? | Only a few | Hundreds | Many, with peaks
- How do you hear that it's down? | A message to me | I notice myself | Someone else watches it

## text
about: writing, documentation, README, blog post, copy, presentation, report
find: writing documentation copywriting
- Who reads it, and what do they know already? | Beginners | People who do this daily | Customers | My boss or investors
- What should they do after reading? | Use something | Decide something | Just understand it
- How should it sound? | Friendly and plain | Formal | Bold and funny
- Which facts must be in it? | I'll give them to you | Take them from the code or files | Leave gaps where you don't know
- How long? | One screen | A few pages | As long as needed

## other
about: anything that fits nowhere else
find:
- Who will use this, and will several do so at the same moment? | Only me | A few, one at a time | Several at the same moment | Anyone on the internet
- What should happen when it stops halfway or gets bad input? | Start over, nothing is lost | Carry on where it stopped | Stop and say clearly what went wrong
- Which rules or limits does it have to follow? | None | Some, I'll write them down | Ask me for each
- How often will it be used? | Once | Now and then | Every day | All the time
- How will you see that it's right? | I try it myself | Tests | Compare with an example
