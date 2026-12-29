---
id: accessibility-audit
name: Accessibility Audit
description: Check and fix web interfaces for keyboard access, screen reader support, contrast and WCAG 2.2 AA. Use when reviewing existing UI for accessibility or building controls that must be accessible.
kind: skill
triggers_positive:
  - check this page for accessibility problems
  - make the modal usable with a keyboard
  - screen reader announces nothing on this button
  - we need to meet WCAG AA
  - fix the color contrast failures
  - add proper labels to the form fields
  - audit focus order in the navigation menu
triggers_negative:
  - Do NOT route here if the task is visual redesign or new page styling (that is frontend UI work).
  - Do NOT route here if the problem is render speed (that is React performance work).
  - Do NOT route here if the work is a command-line tool's output (that is CLI design).
file_signals: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte"]
verification_rules:
  - id: img-missing-alt
    type: regex
    pattern: |-
      <img\b(?!(?:=>|[^<>]){0,400}(?:\balt\s*=|\{\s*\.\.\.))(?:=>|[^<>]){0,400}>
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte"]
    message: Image without alt. Describe it, or use alt="" if decorative.
    severity: error
    bad_example: '<img src="chart.png">'
    good_example: '<img src="chart.png" alt="Revenue by month">'
  - id: clickable-div
    type: regex
    pattern: |-
      <(?:div|span)\b(?!(?:=>|[^<>]){0,300}\brole\s*=)[^<>]{0,300}\s(?:onClick|onclick)\s*=
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte"]
    message: Click handler on a non-interactive element. Use a button or link.
    severity: warning
    bad_example: '<div onClick={open}>Open</div>'
    good_example: '<button type="button" onClick={open}>Open</button>'
  - id: positive-tabindex
    type: regex
    pattern: |-
      \btab[Ii]ndex\s*=\s*["'{]\s*[1-9]
    files: ["*.html", "*.tsx", "*.jsx", "*.vue", "*.svelte"]
    message: Positive tabindex breaks the natural focus order. Use 0 or reorder the DOM.
    severity: warning
    bad_example: '<input tabindex="3">'
    good_example: '<div tabindex="0">'
  - id: zoom-disabled
    type: regex
    flags: i
    pattern: |-
      user-scalable\s*=\s*(?:no|0)\b
    files: ["*.html", "*.tsx", "*.jsx"]
    message: Pinch zoom disabled. Remove user-scalable=no.
    severity: error
    bad_example: '<meta name="viewport" content="width=device-width, user-scalable=no">'
    good_example: '<meta name="viewport" content="width=device-width, initial-scale=1">'
  - id: html-missing-lang
    type: regex
    flags: i
    pattern: |-
      <html(?![^<>]{0,200}\blang\s*=)(?=[\s>])[^<>]{0,200}>
    files: ["*.html"]
    message: No lang attribute on html. Screen readers need it to pick a voice.
    severity: warning
    bad_example: '<html>'
    good_example: '<html lang="en">'
---
# Accessibility Audit

Test with the keyboard and a screen reader, not only an automated scanner; scanners find under half of real problems.

## Keyboard
Tab through the whole task. Every control must be reachable, visibly focused, operable with Enter or Space, and in reading order. Dialogs move focus inside, keep it there, close on Escape and return focus to the opener. Menus and tabs follow the arrow-key patterns users expect.

## Names and structure
- Prefer native elements; a real button beats a div with ARIA.
- Every control has a programmatic name that includes its visible text. Inputs have labels; placeholders are not labels.
- One h1, headings without skipped levels, and landmark regions.
- Announce asynchronous results and errors through a live region, and tie each field error to its input.

## Perception
Body text needs 4.5:1 contrast, large text and control boundaries 3:1. Never convey state by colour alone. Layout must work at 200% zoom and 320px width. Honour reduced-motion. Pointer targets are at least 24px.

## Report
For each issue give the location, who is blocked and how, the WCAG criterion, the severity and the code change. Separate what you verified in a browser from what you inferred by reading source.

## Common traps
- ARIA roles added to elements that then lack the matching keyboard behaviour.
- `aria-hidden` on a container that still holds focusable controls.
- Icon-only buttons with no accessible name, and toggles that never expose their pressed or expanded state.
- Toasts that disappear before anyone can read or reach them.
