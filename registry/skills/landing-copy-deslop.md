---
id: landing-copy-deslop
name: Landing Copy De-slop
description: Rewrite marketing and product copy so it is specific, plain and believable. Use for headlines, hero text, feature descriptions, calls to action and launch announcements.
kind: skill
triggers_positive:
  - rewrite our homepage headline
  - this marketing copy sounds like a robot wrote it
  - write hero text for the launch
  - make the feature descriptions more concrete
  - tighten the call to action wording
  - draft the product announcement blurb
  - cut the buzzwords from this page
triggers_negative:
  - Do NOT route here if the task is visual layout, colours or components (that is frontend UI work).
  - Do NOT route here if the text is a README, API reference or how-to guide (that is technical documentation).
  - Do NOT route here if the text is a commit message or changelog entry (that is git hygiene).
file_signals: ["*.md", "*.mdx", "*.html", "*.tsx"]
verification_rules:
  - id: stock-phrases
    type: regex
    flags: i
    pattern: |-
      \b(?:supercharge your|unlock the (?:full )?(?:power|potential)|take your [\w ]{1,30}? to the next level|unleash (?:the|your)|in today's fast-paced|look no further|say goodbye to)\b
    files: ["*.html", "*.tsx", "*.jsx", "*.mdx", "*copy*.md", "*landing*.md"]
    message: Stock phrase. State what changes for the reader, concretely.
    severity: error
    bad_example: 'Unlock the power of your data.'
    good_example: 'See which invoices are late, sorted by amount.'
  - id: buzzwords
    type: regex
    flags: i
    pattern: |-
      \b(?:seamless(?:ly)?|effortless(?:ly)?|cutting-edge|revolutionary|game[- ]chang\w+|best-in-class|world-class|synergy|delve)\b
    files: ["*.html", "*.tsx", "*.jsx", "*.mdx", "*copy*.md", "*landing*.md"]
    message: Buzzword. Replace with a fact or delete it.
    severity: warning
    bad_example: 'A revolutionary, seamless platform'
    good_example: 'A calendar that books rooms'
  - id: not-just-framing
    type: regex
    flags: i
    pattern: |-
      \b(?:it's|this is) not just\b
    files: ["*.html", "*.tsx", "*.jsx", "*.mdx", "*.md"]
    message: '"Not just X, it''s Y" framing. Say Y.'
    severity: warning
    bad_example: "It's not just a tracker."
    good_example: 'It tracks parcels and emails the customer.'
  - id: exclamation-pileup
    type: regex_max
    max: 2
    pattern: |-
      [A-Za-z]!(?=\s|<|$)
    files: ["*.html", "*.mdx", "*copy*.md", "*landing*.md"]
    message: Too many exclamation marks. Let the fact carry the excitement.
    severity: warning
    bad_example: 'Fast! Cheap! Easy!'
    good_example: 'Fast, cheap and easy.'
---
# Landing Copy De-slop

Good copy lets a stranger say what the product is, who it is for and what to do next after five seconds.

## Gather facts first
Before writing, list the audience, the job they are doing today, what is painful about it, what the product does, and any numbers that are true. If a number or quote is missing, ask or leave a marked placeholder. Never invent customers, statistics, awards or testimonials.

## Headline
Name the outcome or the thing in the reader's words. "Payroll for restaurants with tipped staff" beats any promise about the future of work. Keep it under about twelve words. The test: could a competitor in another industry use the same sentence? If yes, rewrite.

## Body
- One idea per sentence; verbs over nouns ("export" rather than "export functionality").
- Turn each adjective into evidence: instead of "fast", give the time it takes.
- Feature blurbs follow action, object, consequence: "Scan a receipt and it lands in the right expense line."
- Address the obvious doubt (price, migration, lock-in) directly.

## Calls to action
The button says what happens: "Start a 14-day trial", "Download the sample report". One primary action per screen. Put the condition next to it (card needed or not).

## Habits to cut
Groups of three by reflex, rhetorical questions as openers, "whether you are X or Y", stacked em dashes, and a closing paragraph that repeats the top.

## Deliverable
Give the revised text, and when there was an original, a short note on what was removed and which claims still need proof. Offer at most two headline alternatives, each taking a different angle.
