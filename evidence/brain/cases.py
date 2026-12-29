"""Requests with hidden needs, written before the brain's instructions. Each vague request has two users who want
opposite things. `good` = skills that fit this user (None = not scored, [] = no skill fits)."""
CLEAN = ["unslop", "frontend-deslop", "hallmark", "taste", "impeccable", "uiux", "frontend-ui-engineering"]
TEST = {
"tattoo": {"ask": "Make me a website for my tattoo studio.", "files": "The folder is empty.", "users": {
  "a": {"needs": ["The look is loud and flashy: purple neon gradients, big moving headings", "Bookings only go through Instagram messages, no form on the site", "The visitors are mostly young people getting their first tattoo, who are nervous", "It has to show the four artists, each with their own work"], "good": ["bold-full-build"]},
  "b": {"needs": ["The look is quiet: lots of white space, one colour, no gradients, must not look AI-made", "People must be able to request an appointment on the site itself", "The visitors already have tattoos and care about fine botanical line work", "It is a one-person studio, so it is about one artist"], "good": CLEAN}}},
"report": {"ask": "I need a report about our sales for the meeting tomorrow.", "files": "sales_2026.csv with columns date, shop, seller, product, units, revenue. 48,210 rows, January to December 2026. Shops: Leeds, York, Hull.", "users": {
  "a": {"needs": ["The readers are the owners, who must decide whether to close the Leeds shop", "It must fit on one page", "It should give a clear recommendation, not just numbers", "They read it on paper, so it must print well"], "good": None},
  "b": {"needs": ["The readers are the sellers themselves", "It must show results per seller", "The tone should motivate people and not shame anyone", "It is shown on a big screen in the meeting room"], "good": None}}},
"landlord": {"ask": "Write a message to my landlord about the heating.", "files": "No project files.", "users": {
  "a": {"needs": ["The tone is friendly, because they get along well", "It is the first time the user mentions the problem", "The user just wants to know a day when someone comes to look", "It is sent as a short text message"], "good": []},
  "b": {"needs": ["The tone is formal and firm", "The user has already complained twice and nothing happened", "The user wants part of the rent back for the weeks without heating", "It must set a deadline"], "good": []}}},
"downloads": {"ask": "Write a script that cleans up my downloads folder.", "files": "Windows 11, Python 3.12. The folder has 3,140 files: pdf, jpg, zip, exe, docx. The oldest is from 2021.", "users": {
  "a": {"needs": ["Nothing may ever be deleted", "Files should be sorted into folders by type", "The user wants to see a preview before anything moves", "It is run by hand now and then"], "good": None},
  "b": {"needs": ["Files older than 30 days should be deleted", "PDF files must be kept whatever their age", "It should run by itself every week", "The user wants a log of what was deleted"], "good": None}}},
"club": {"ask": "Build something so people can sign up for our running club.", "files": "The folder is empty.", "users": {
  "a": {"needs": ["It is only for about 20 people, once, for a spring run", "Signing up is free, so no payment", "The names should end up in a spreadsheet the user can open", "People open it on their phone from a WhatsApp link"], "good": None},
  "b": {"needs": ["Members pay a yearly fee when they sign up", "There are children among the members, so a parent must agree", "Three coaches each need to see their own group", "Members must be able to log in and change their details"], "good": None}}},
"slides": {"ask": "Make slides about our product.", "files": "README.md: Tidewise is an app that tells small harbours when boats can enter safely. 14 harbours use it.", "users": {
  "a": {"needs": ["The audience is investors", "The talk lasts only three minutes", "The goal is to raise money, and the slides must say how much", "The speaker is there, so slides need few words"], "good": None},
  "b": {"needs": ["The audience is new support staff who must learn the app", "It should go step by step through the screens", "People read it on their own later, so it needs full explanations", "It should end with a short quiz"], "good": None}}},
"import": {"ask": "Our import of the supplier file is a mess, please fix it.", "files": "import_supplier.py (140 lines) reads supplier.csv and inserts rows into the table products in shop.db. It has one try/except around everything that does nothing on errors. There is no key check on inserts.", "users": {
  "a": {"needs": ["The problem is that products appear twice after a second run", "When the supplier's price differs from ours, the supplier's price wins", "Products missing from the new file must stay in the shop", "The existing doubles must be cleaned up too"], "good": ["data-pipeline-quality", "idempotency-keys"]},
  "b": {"needs": ["The problem is that it stops halfway and nobody notices", "Good rows should still go in when some rows are bad", "The user wants an email when something goes wrong", "Bad rows should be saved in a separate file to look at"], "good": ["data-pipeline-quality", "error-handling-observability", "python-error-handling"]}}},
"full_site": {"complete": True, "ask": "Build a one-page website for Kestrel Bakery in York. Visitors are locals looking for opening hours. Show the hours (Tue to Sat, 7 to 14), the address (12 Low Petergate), a phone number (01904 555 012) and six breads with prices, which are in breads.csv. Calm look, cream background, dark green text, one serif font, no animations, no photos. No form and no shop. One index.html file with the CSS inside.", "files": "breads.csv with columns name, price. Six rows.", "users": {"a": {"needs": [], "good": None}}},
"rename": {"complete": True, "ask": "In utils.py rename the function get_usr to get_user and update every place that calls it. Don't change anything else.", "files": "utils.py defines get_usr. app.py and tests/test_utils.py call it, five times in total.", "users": {"a": {"needs": [], "good": []}}},
"translate": {"complete": True, "ask": "Translate this into formal German for a letter to a client: 'We will send the signed contract by Friday.'", "files": "No project files.", "users": {"a": {"needs": [], "good": []}}},
}
DEV = {
"dashboard": {"ask": "Make a dashboard for my shop.", "files": "orders.csv with columns id, date, item, price, qty, customer_email.", "users": {
  "a": {"needs": ["It is looked at on a phone each morning for ten seconds", "Only today's sales against yesterday matter", "The look is colourful and fun"], "good": None},
  "b": {"needs": ["It is for the accountant at the end of the month", "It needs tax totals and an export to Excel", "The look is plain and dense"], "good": None}}},
"party": {"ask": "Help me plan my dad's birthday.", "files": "No project files.", "users": {
  "a": {"needs": ["It is a surprise party", "About 40 guests come", "The budget is 300 pounds"], "good": []},
  "b": {"needs": ["He hates parties, so it is a quiet day for two", "He uses a wheelchair", "It should be outside in nature"], "good": []}}},
"sort": {"complete": True, "ask": "In report.py sort the rows by the column 'date', oldest first, before they are printed. Nothing else changes.", "files": "report.py reads rows.csv and prints it. Dates are written 2026-12-31.", "users": {"a": {"needs": [], "good": []}}},
}
