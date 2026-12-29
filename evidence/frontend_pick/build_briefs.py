"""Write briefs/<id>/{simple,large}.txt and facts.json. Both prompt sizes carry the same facts."""
import json
from pathlib import Path

B = {
 "pilot": ("Make a one-page website for Tidewell, a swimming school in Bristol. Lessons cost £18, run on Monday and Thursday evenings, and people book by emailing swim@tidewell.example.",
  "Most visitors are adults who never learned to swim and feel embarrassed about it.\nSections: opening, how a lesson works, times and price, how to book.\nThe tone is calm and kind, never sporty or loud. We want it to feel quiet and warm, like the pool before anyone gets in.",
  [["tidewell"], ["bristol"], ["£18"], ["monday", "mon "], ["thursday", "thu"], ["swim@tidewell.example"]]),
 "bakery": ("Make a one-page website for Night Oven, a bakery in Leeds that bakes overnight and opens from 5am to 11am. It sells sourdough for £4.20, rye for £4.80 and cardamom buns for £2.60. People can reserve a loaf by calling 0113 496 0182.",
  "Our customers are nurses, bus drivers and bakers' neighbours coming off or going on shift. They look at the page on a phone, often in the dark, to check whether we're open and what's left to buy.\nSections: opening, what we bake and what it costs, how the night runs, how to reserve and when to come.\nThe tone is dry, warm and brief, like the person behind the counter at 5am. We want people to feel the place is awake when everything else is shut. The prices and hours matter more than any story about us.",
  [["night oven"], ["leeds"], ["5am", "5 am", "5:00", "05:00", "5.00"], ["11am", "11 am", "11:00", "11.00"], ["4.20"], ["4.80"], ["2.60"], ["0113 496 0182", "01134960182"]]),
 "software": ("Make a one-page website for Ledgerline, software that chases late invoices for freelancers. It connects to a bank account, sends reminders on day 3, day 10 and day 21, and stops when the money arrives. It costs £9 a month with a 30-day free trial.",
  "Our customers are illustrators, translators and developers who work alone. They hate asking for money and have usually just been ignored by a client. They'll read the page at a desk in the evening.\nSections: opening, how the reminders work from start to finish, what a reminder says, price, a short list of questions and answers.\nThe tone is matter-of-fact and slightly on their side, never pushy. We want people to feel relief that somebody else will send the awkward email. We're new, so we have no customer quotes or numbers yet and don't want to pretend.",
  [["ledgerline"], ["day 3", "3 days", "day three"], ["day 10", "10 days", "day ten"], ["day 21", "21 days"], ["£9"], ["30-day", "30 day", "thirty"], ["bank"]]),
 "museum": ("Make a one-page website for the Museum of Lost Sounds in Glasgow, where visitors listen to sounds that no longer exist, such as a dial-up modem, a typewriter office and a steam ferry. It is open Wednesday to Sunday, 10am to 6pm. Entry is £7, and free for under-16s.",
  "Our visitors are curious adults and families with children aged about 8 to 14 planning a weekend. Many have never heard of us and will decide in a few seconds.\nSections: opening, a few of the sounds and what they were, what a visit is like, times, prices and where we are.\nThe tone is curious, precise and a little playful, like a good museum label. We want people to feel they can almost hear the sounds from the page. We have no photographs to give you, and the page itself shouldn't play audio by itself.",
  [["museum of lost sounds"], ["glasgow"], ["modem"], ["typewriter"], ["ferry"], ["wed"], ["sun"], ["10am", "10 am", "10:00", "10.00"], ["6pm", "6 pm", "18:00", "6:00", "6.00"], ["£7"], ["under-16", "under 16", "under‑16", "under 16s"]]),
}
FOOT = "\n\nWrite the whole page in one file called index.html, with its CSS and any JavaScript inside. Don't load anything from outside except, if you want them, fonts from Google Fonts. No pictures are supplied. You can't run commands or open a browser, and nobody can answer questions, so make the choices yourself and write the finished page now."
for k, (simple, more, facts) in B.items():
    d = Path("briefs") / k
    d.mkdir(parents=True, exist_ok=True)
    (d / "simple.txt").write_text(simple + FOOT, encoding="utf-8", newline="\n")
    (d / "large.txt").write_text(simple + "\n\n" + more + FOOT, encoding="utf-8", newline="\n")
    (d / "facts.json").write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
