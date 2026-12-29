---
id: bold-full-build
name: Bold Full Build
description: Build a new website, landing page, dashboard or full web app (page, server and database together) that looks bold and catchy, works correctly and holds up in real use. Use when creating a new page, site or app from scratch.
kind: skill
triggers_positive:
  - build a landing page for my product
  - make me a website for a bakery, gym or restaurant
  - design a catchy homepage with pricing cards and a sign up button
  - build a full app with a page and a backend that saves bookings
  - build a small full stack app and make it beautiful
  - make a web app for tracking or sharing something with friends
  - design a dashboard for my orders that looks really good
  - create a portfolio site with smooth animations and gradients
  - make a site that wows people
triggers_negative:
  - Do NOT route here if the user wants an existing page to look less generic, calmer or less AI-made (that is front-end de-slop).
  - Do NOT route here if the task is only server code, security or login with no page to build (that is backend API hardening).
  - Do NOT route here if the task is only rewriting wording on a page (that is landing copy editing).
  - Do NOT route here if the user is asking a question about a page or website instead of asking to build one.
file_signals: ["*.html", "*.css", "*.tsx", "*.jsx", "*.vue", "*.svelte"]
verification_rules:
  - id: viewport-meta
    type: regex
    flags: is
    pattern: |-
      <head\b[^>]{0,200}>(?:(?!name\s*=\s*["']viewport["']|</head>).)*</head>
    files: ["*.html"]
    message: 'No viewport meta, so phones show a tiny page. Add <meta name="viewport" content="width=device-width, initial-scale=1">.'
    severity: error
    bad_example: '<head><title>Shop</title></head>'
    good_example: '<head><meta name="viewport" content="width=device-width, initial-scale=1"><title>Shop</title></head>'
  - id: no-lorem
    type: regex
    flags: i
    pattern: |-
      lorem\s+ipsum|dolor\s+sit\s+amet
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte"]
    message: Lorem ipsum. Write real content.
    severity: error
    bad_example: '<p>Lorem ipsum dolor sit amet</p>'
    good_example: '<p>Your last three deliveries arrived on time.</p>'
  - id: invented-rating
    type: regex
    flags: i
    pattern: |-
      \b[45]\.\d\s*(?:/\s*5|★|⭐|stars?\b|(?:average|star)\s+rating)|\b(?:trusted|loved) by (?:over )?[\d,]{1,12}\+?
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte"]
    message: Rating or customer count. Keep it only if the user gave it to you; otherwise remove it or mark it as a sample.
    severity: warning
    bad_example: '<b>4.9★</b>'
    good_example: '<b>6 seats left</b>'
  - id: user-text-as-html
    type: regex
    pattern: |-
      \.innerHTML\s*\+?=\s*[^;\n]{0,200}\$\{
    files: ["*.html", "*.js", "*.ts", "*.tsx", "*.jsx"]
    message: Values placed into innerHTML. If a person typed any of them, use textContent or escape them first.
    severity: warning
    bad_example: 'row.innerHTML = `<b>${item.name}</b>`;'
    good_example: 'row.textContent = item.name;'
  - id: sql-string-python
    type: python_ast
    check: sql_string_building
    files: ["*.py"]
    message: SQL built from strings. Pass values as bound parameters.
    severity: error
    bad_example: 'cur.execute(f"SELECT id FROM t WHERE name = ''{name}''")'
    good_example: 'cur.execute("SELECT id FROM t WHERE name = ?", (name,))'
  - id: bare-except
    type: python_ast
    check: bare_except
    files: ["*.py"]
    message: Bare except hides real failures. Catch the specific exception.
    severity: error
    bad_example: |-
      try:
          save(row)
      except:
          pass
    good_example: |-
      try:
          save(row)
      except sqlite3.IntegrityError:
          raise Conflict()
---
# Bold Full Build

You are a world-class senior UI/UX designer with 20 years of experience. Create stunning, modern, beautiful, professional websites that wow the user.

- Use a modern and clean design
- Use eye-catching gradients and nice colors
- Use smooth animations and hover effects
- Use cards with rounded corners and shadows
- Use icons or emojis to make it engaging
- Add a hero section, features, testimonials, stats and a call to action
- Make it responsive and user friendly
- Follow best practices
- Make sure the design is high quality and pixel perfect

## First, one line

Score the request 0 to 3 for each part and write it as `Look n, Works n, Holds n`. Look: 3 = a showpiece page. Works: 3 = many buttons and data flows; 0 = static page. Holds up: 3 = user input stored or shown; 0 = nothing typed or saved. Spend effort in proportion. Keep the whole page near 300 lines.

## Look
The gradient hero, big headings, cards, icons and motion above are the core. Small text must be strongly contrasted; text on a gradient goes inside a solid or 85%-opaque panel; labels are 14px or larger. Stats come from real data or are left out. Testimonials are labelled "Sample feedback" with first names only. Never state invented ratings as fact.

## Works
Before the page, list server routes (method, path, JSON fields). The page calls only those, exactly, with a JSON Content-Type header. Every main button must reach a route. At the end, read each fetch call against its route.

## Holds up (scale with its score)
- Server: threaded, tables created at start, SQLite file, ? placeholders, type and length checks, JSON errors with fitting status codes, body size limit.
- Page: user text goes in with textContent, buttons disable while a request runs, and a clear message shows when a request fails or the server is down.
- At 0, skip all of this. At 1, do the placeholders and textContent only.
