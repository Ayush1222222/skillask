---
id: frontend-deslop
name: Frontend De-slop
description: Restyle web UI (pages, dashboards, components, Tailwind or CSS) so that it looks distinctive and calm instead of generic or machine-generated. Use when the user says a page looks generic, templated or AI-made, or asks for a page that avoids that look.
kind: skill
triggers_positive:
  - make this UI look less generic
  - restyle this page so it does not look AI-generated
  - build a page without the purple gradient template look
  - style this component with Tailwind
  - redesign the hero section
  - build a settings screen with grouped form fields
  - my site looks like every other AI-made site
  - turn this mockup into HTML and CSS
triggers_negative:
  - Do NOT route here if the user wants a new bold, catchy website or app and says nothing against the generic look (that is a bold full build).
  - Do NOT route here if the task is rewriting marketing wording without layout work (that is landing page copy editing).
  - Do NOT route here if the complaint is slow rendering or too many re-renders (that is React performance work).
  - Do NOT route here if the task is keyboard, screen reader or WCAG compliance checking (that is an accessibility audit).
  - Do NOT route here if the work is server-side endpoints with no visible interface.
file_signals: ["*.html", "*.css", "*.scss", "*.tsx", "*.jsx", "*.vue", "*.svelte", "tailwind.config.*"]
verification_rules:
  - id: no-default-ai-font
    type: regex
    flags: i
    pattern: |-
      (?:font-?family\s*:|--font-[\w-]{1,30}\s*:|\bsans\s*:\s*\[)\s*["']{0,2}(?:Inter|Geist)\b(?![ \t]+Tight)|fonts\.googleapis\.com/css2?\?family=(?:Inter|Geist)(?![+\w])|import\s*\{[^}]{0,120}\b(?:Inter|Geist|Geist_Mono)\b[^}]{0,120}\}\s*from\s*["']next/font/google["']|from\s*["']geist/font
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.ts", "*.js"]
    message: Inter and Geist are the default AI look. Pick a typeface that fits the subject (see "Type").
    severity: error
    bad_example: 'body { font-family: "Inter", sans-serif; }'
    good_example: 'body { font-family: "Source Serif 4", Georgia, serif; }'
  - id: no-purple-gradient-css
    type: regex
    flags: i
    pattern: |-
      (?:linear|radial|conic)-gradient\([^;{}]{0,200}?(?:#(?:6366f1|4f46e5|4338ca|818cf8|8b5cf6|7c3aed|6d28d9|a78bfa|a855f7|9333ea|7e22ce|c084fc|667eea|764ba2)\b|\b(?:indigo|violet|purple|blueviolet|rebeccapurple)\b)
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Indigo/violet/purple gradient. Use a flat colour drawn from the product's own palette.
    severity: error
    bad_example: '.hero { background: linear-gradient(135deg, #667eea, #764ba2); }'
    good_example: '.hero { background: #14261f; }'
  - id: no-purple-gradient-tailwind
    type: regex
    pattern: |-
      \b(?:from|via|to)-(?:indigo|violet|purple)-\d{2,3}\b
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Tailwind indigo/violet/purple gradient stop. Use a solid background in a chosen brand colour.
    severity: error
    bad_example: '<div class="bg-gradient-to-r from-indigo-500 via-purple-500 to-pink-500">'
    good_example: '<div class="bg-emerald-950 text-stone-50">'
  - id: no-pill-badge-css
    type: regex
    flags: i
    pattern: |-
      \.[\w-]{0,40}(?:badge|pill|chip|eyebrow)[\w-]{0,40}[^{}]{0,80}\{[^{}]{0,400}?border-radius\s*:\s*(?:9{3,5}px|100vmax|100px)
    files: ["*.css", "*.scss", "*.html", "*.vue", "*.svelte", "*.astro"]
    message: Pill-shaped badge. Use a small radius (2-6px) or plain text with a rule.
    severity: error
    bad_example: '.badge { padding: 2px 10px; border-radius: 999px; }'
    good_example: '.badge { padding: 2px 8px; border-radius: 3px; }'
  - id: no-pill-badge-tailwind
    type: regex
    pattern: |-
      class(?:Name)?\s*=\s*["'](?=[^"']{0,300}(?<![\w-])rounded-full(?![\w-]))(?=[^"']{0,300}(?<![\w-])px-(?:2|2\.5|3|3\.5|4)(?![\w.]))(?=[^"']{0,300}(?<![\w-])py-(?:0\.5|1|1\.5)(?![\w.]))
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: rounded-full pill badge. Use rounded-sm or rounded-md (avatars and dots are fine).
    severity: error
    bad_example: '<span class="rounded-full bg-blue-100 px-3 py-1 text-xs">New</span>'
    good_example: '<img class="h-10 w-10 rounded-full" src="a.jpg" alt="Ada">'
  - id: large-radius-review
    type: regex
    pattern: |-
      border-radius\s*:\s*9{3,5}px
    files: ["*.css", "*.scss", "*.html"]
    message: Fully rounded corners. Keep only for toggles, progress bars and avatars.
    severity: warning
    bad_example: '.cta { border-radius: 9999px; }'
    good_example: '.avatar { border-radius: 50%; }'
  - id: generic-three-card-grid
    type: regex
    pattern: |-
      (?<![\w-])grid-cols-3(?![\w-])|repeat\(\s*3\s*,\s*(?:1fr|minmax\([^)]{0,40}\))\s*\)
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Three equal cards. Fine for real tiers; otherwise let the most important item be bigger or use a list.
    severity: warning
    bad_example: '<div class="grid md:grid-cols-3 gap-8">'
    good_example: '<div class="grid md:grid-cols-[2fr_1fr] gap-8">'
  - id: no-left-accent-stripe
    type: regex
    flags: i
    pattern: |-
      border-(?:left|inline-start)\s*:\s*[3-6]px\s+solid\s+(?!transparent|currentcolor|inherit)|(?<![\w-])border-l-(?:4|8)(?![\w-])
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Thick coloured left stripe on a card or callout. Use spacing, a full hairline border or a background tint.
    severity: error
    bad_example: '.card { border-left: 4px solid #3b82f6; }'
    good_example: '.card { border: 1px solid #d6d3d1; }'
  - id: excessive-shadows
    type: regex_max
    max: 3
    pattern: |-
      (?<![\w-])shadow-(?:lg|xl|2xl)(?![\w-])|box-shadow\s*:\s*-?\d+(?:px)?\s+-?\d+(?:px)?\s+(?:2\d|[3-9]\d|\d{3})px
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Many large drop shadows. Reserve elevation for things that really float (menus, dialogs).
    severity: warning
    bad_example: 'shadow-xl shadow-xl shadow-2xl shadow-lg'
    good_example: 'shadow-sm shadow-lg'
  - id: no-gradient-text
    type: regex
    pattern: |-
      (?<![\w-])bg-clip-text(?![\w-])|background-clip\s*:\s*text\b
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Gradient-filled text. Set headings in one solid colour and get emphasis from size or weight.
    severity: error
    bad_example: '<h1 class="bg-clip-text text-transparent">Ship</h1>'
    good_example: '<h1 class="text-stone-900">Ship</h1>'
  - id: glassmorphism
    type: regex
    pattern: |-
      (?<![\w-])backdrop-blur(?:-\w+)?(?![\w-])|backdrop-filter\s*:\s*blur\(
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Frosted-glass blur. Use an opaque surface unless content must show through.
    severity: warning
    bad_example: '<div class="backdrop-blur-lg bg-white/10">'
    good_example: '<div class="bg-white border border-stone-200">'
  - id: no-emoji-icons
    type: regex
    pattern: |-
      >\s*[\U0001F300-\U0001FAFF\u2728\u26A1\u2B50\u2705]\uFE0F?\s*<|\bicon\s*[:=]\s*["'][\U0001F300-\U0001FAFF\u2728\u26A1\u2B50\u2705]
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Emoji used as an icon. Use an SVG from one icon set, or no icon.
    severity: error
    bad_example: '<div class="icon">🚀</div>'
    good_example: '<svg aria-hidden="true" viewBox="0 0 16 16"><path d="M2 8h12"/></svg>'
  - id: hover-lift
    type: regex
    pattern: |-
      hover:-translate-y-\d|hover:scale-(?:105|110)\b|:hover\s*\{[^{}]{0,300}?transform\s*:\s*(?:translateY\(\s*-|scale\(\s*1\.0)
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Hover lift or zoom on cards. Signal hover with a colour or border change.
    severity: warning
    bad_example: '<div class="hover:-translate-y-1 hover:shadow-xl">'
    good_example: '<a class="hover:underline">'
  - id: no-cliche-phrases
    type: regex
    flags: i
    pattern: |-
      \b(?:supercharge your|unlock the (?:full )?(?:power|potential)|take your [\w ]{1,30}? to the next level|unleash (?:the|your)|revolutioni[sz]e (?:the way|your)|in today's fast-paced)\b
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Stock marketing phrase. Say what the product does, with a concrete noun and number.
    severity: error
    bad_example: '<h1>Supercharge your workflow</h1>'
    good_example: '<h1>Invoices sent the day the job ends</h1>'
  - id: vague-adjectives
    type: regex
    flags: i
    pattern: |-
      \b(?:seamless(?:ly)?|effortless(?:ly)?|cutting-edge|next-generation|blazing(?:ly)?[- ]fast)\b
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Empty adjective. Replace with the measurable fact behind it.
    severity: warning
    bad_example: '<p>A seamless experience.</p>'
    good_example: '<p>Exports 10,000 rows in 4 seconds.</p>'
  - id: no-lorem
    type: regex
    flags: i
    pattern: |-
      lorem\s+ipsum|dolor\s+sit\s+amet
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Lorem ipsum. Write realistic content or ask for it.
    severity: error
    bad_example: '<p>Lorem ipsum dolor sit amet</p>'
    good_example: '<p>Your last three deliveries arrived on time.</p>'
  - id: fake-social-proof
    type: regex
    flags: i
    pattern: |-
      \b(?:John|Jane) Doe\b|\bAcme (?:Inc|Corp)\b|\btrusted by (?:over )?[\d,]{1,12}\+? (?:teams|companies|developers|users)
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Invented testimonial or usage claim. Use real ones or leave a clearly marked slot.
    severity: warning
    bad_example: '<p>Trusted by 10,000+ teams</p>'
    good_example: '<p>Used by the Harbor Street clinic since March.</p>'
  - id: eyebrow-label
    type: regex
    pattern: |-
      class(?:Name)?\s*=\s*["'](?=[^"']{0,300}(?<![\w-])uppercase(?![\w-]))(?=[^"']{0,300}(?<![\w-])tracking-(?:wide|wider|widest)(?![\w-]))
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Tracked uppercase eyebrow above a heading. Usually the heading alone is enough.
    severity: warning
    bad_example: '<p class="text-sm uppercase tracking-widest">Features</p>'
    good_example: '<h2 class="text-2xl font-semibold">What it exports</h2>'
  - id: transition-all
    type: regex
    pattern: |-
      (?<![\w-])transition-all(?![\w-])|transition\s*:\s*all\b
    files: ["*.css", "*.scss", "*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: transition-all animates layout too. Name the properties that change.
    severity: warning
    bad_example: '.btn { transition: all 0.3s; }'
    good_example: '.btn { transition: background-color 120ms; }'
  - id: viewport-meta
    type: regex
    flags: is
    pattern: |-
      <head\b[^>]{0,200}>(?:(?!name\s*=\s*["']viewport["']|</head>).)*</head>
    files: ["*.html"]
    message: 'No viewport meta. Add <meta name="viewport" content="width=device-width, initial-scale=1">.'
    severity: error
    bad_example: '<head><title>Shop</title></head>'
    good_example: '<head><meta name="viewport" content="width=device-width, initial-scale=1"><title>Shop</title></head>'
  - id: focus-removed-tailwind
    type: regex
    pattern: |-
      class(?:Name)?\s*=\s*["'](?![^"']*focus(?:-visible|-within)?:(?:ring|border|bg-|shadow|underline|outline-(?!none|hidden)))[^"']*(?<![\w-])outline-(?:none|hidden)(?![\w-])
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Focus outline removed. Add focus-visible:ring-2 here, or confirm the wrapper shows focus-within styling.
    severity: warning
    bad_example: '<input class="border outline-none">'
    good_example: '<input class="border focus-visible:outline-none focus-visible:ring-2">'
  - id: focus-removed-css
    type: regex
    pattern: |-
      outline\s*:\s*(?:none|0)\s*(?=[;}])
    files: ["*.css", "*.scss", "*.html", "*.vue", "*.svelte"]
    message: Outline removed. Confirm a visible :focus-visible style replaces it.
    severity: warning
    bad_example: 'button:focus { outline: none; }'
    good_example: 'button:focus-visible { outline: 2px solid #14261f; }'
  - id: popular-plan-pill
    type: regex
    flags: i
    pattern: |-
      >\s*(?:most popular|best value)\s*<
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Floating "Most popular" tag. Say who the plan is for in one plain line instead.
    severity: warning
    bad_example: '<span>Most popular</span>'
    good_example: '<p>For teams that bill more than 20 clients.</p>'
  - id: no-gradient-blobs
    type: regex
    pattern: |-
      class(?:Name)?\s*=\s*["'](?=[^"']{0,300}(?<![\w-])blur-(?:2xl|3xl)(?![\w-]))(?=[^"']{0,300}(?<![\w-])rounded-full(?![\w-]))
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro"]
    message: Decorative blurred blob. Remove it; use real imagery or empty space.
    severity: error
    bad_example: '<div class="absolute h-72 w-72 rounded-full bg-pink-400 blur-3xl"></div>'
    good_example: '<figure><img src="ledger.jpg" alt="Filled-in job ledger"></figure>'
---
# Frontend De-slop

The goal is an interface that could only belong to this product. Decide the three things below before writing markup, and state them in one or two lines.

## Start from the subject
Name the product, who uses it, and the single job of this screen. Borrow the visual language from that world: a freight tool can look like a manifest, a recipe app like a printed card. If nothing about the design would change after swapping the product name, start over.

## Type
Choose one face for headings and, if needed, one for body text, for a reason you can say. Options to weigh: Source Serif 4, Newsreader or Fraunces for editorial or trust; IBM Plex Sans or Public Sans for dense tools; Space Grotesk or Bricolage Grotesque for character; a system stack when speed matters most. Set a scale with real contrast (for example 14, 16, 22, 36, 60). Keep body line length between 45 and 75 characters.

## Palette
One ink, one paper, one accent, plus greys tinted toward the accent. Take the accent from the subject (packing-tape amber, court green, oxide red). Flat fills beat gradients. Use the accent only where the user should act or look. Check body text reaches 4.5:1 contrast.

## Layout
- Let importance set size. One large item and two small ones says more than three equal boxes.
- Prefer tables, lists and split columns when the content is comparative or sequential.
- Put the real product (screenshot, sample record, working input) in the first screen instead of a slogan and two buttons.
- Separate with space and hairlines first, borders second, shadows last.
- Corner radius: one or two values, small, used consistently.

## Behaviour
Every interactive element needs visible hover and keyboard focus states. Animate only named properties, under 200ms, and respect `prefers-reduced-motion`. Design empty, loading and error states. Include the viewport meta tag and check a 360px width.

## Content
Write real labels and plausible data. Buttons name the action ("Send invoice"). Never invent testimonials, logos or user counts; leave a marked slot and say so.

## Before finishing
Re-read the output and remove anything you added only because pages usually have it: eyebrow labels, icon rows, blurred shapes, a "Most popular" tag, a closing call-to-action that repeats the hero.
