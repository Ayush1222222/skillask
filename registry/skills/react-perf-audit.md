---
id: react-perf-audit
name: React Performance Audit
description: Find and fix slow rendering, excess re-renders, large bundles and data-fetch waterfalls in React and Next.js apps. Use when a React UI feels laggy or loads slowly.
kind: skill
triggers_positive:
  - my React app re-renders too much
  - typing in the search box is laggy
  - reduce the Next.js bundle size
  - the list freezes when it has thousands of rows
  - improve Largest Contentful Paint
  - why is this component so slow
  - stop the request waterfall on page load
triggers_negative:
  - Do NOT route here if the task is visual design or restyling (that is frontend UI work).
  - Do NOT route here if the slowness is in a database query or server endpoint (that is query optimisation).
  - Do NOT route here if the task is fixing TypeScript type errors (that is TypeScript strictness).
  - Do NOT route here if the project does not use React.
file_signals: ["package.json", "*.tsx", "*.jsx", "next.config.*", "vite.config.*"]
verification_rules:
  - id: random-key
    type: regex
    pattern: |-
      \bkey=\{\s*(?:Math\.random\(\)|crypto\.randomUUID\(\)|Date\.now\(\))
    files: ["*.tsx", "*.jsx"]
    message: A new key every render remounts the item. Use a stable id from the data.
    severity: error
    bad_example: '<Row key={Math.random()} />'
    good_example: '<Row key={item.id} />'
  - id: index-key
    type: regex
    pattern: |-
      \bkey=\{\s*(?:index|idx|i)\s*\}
    files: ["*.tsx", "*.jsx"]
    message: Index keys break when items are reordered or removed. Prefer a data id.
    severity: warning
    bad_example: '<li key={index}>'
    good_example: '<li key={todo.id}>'
  - id: inline-context-value
    type: regex
    pattern: |-
      (?:\.Provider|Context)\s+value=\{\{
    files: ["*.tsx", "*.jsx"]
    message: New context object each render re-renders all consumers. Memoise it or split the context.
    severity: warning
    bad_example: '<Theme.Provider value={{ mode, setMode }}>'
    good_example: '<Theme.Provider value={themeValue}>'
  - id: whole-lodash-import
    type: regex
    flags: m
    pattern: |-
      ^\s*import\s+(?:_|\*\s+as\s+_)\s+from\s+["']lodash["']
    files: ["*.tsx", "*.jsx", "*.ts"]
    message: Whole-library import. Import the single function (lodash/debounce) or use lodash-es.
    severity: warning
    bad_example: 'import _ from "lodash";'
    good_example: 'import debounce from "lodash/debounce";'
---
# React Performance Audit

Profile first. Memoising without a measurement adds code and often changes nothing.

## Measure
Reproduce the slow interaction in a production build. Use the React Profiler to see which components render and why, the browser performance panel for long tasks, and a bundle analyser for load size. Record a number (interaction time, LCP, kilobytes) to compare against.

## Re-renders
- Move state down to the component that uses it, or pass static subtrees as `children`. This often removes the need for memo.
- Split contexts by how often they change.
- Add `memo`, `useMemo` and `useCallback` only where the profiler shows cost and the inputs are stable. If the React Compiler is enabled, do not hand-memoise what it covers.
- Do not copy props into state or compute derived data in an effect; compute it during render.

## Long lists and input lag
Virtualise lists beyond a few hundred rows. Keep the input's state urgent and defer the expensive view with `useDeferredValue` or `startTransition`. Debounce network calls, not the keystroke display.

## Loading
- Fetch in parallel; a child that fetches after its parent finishes is a waterfall.
- In Next.js keep components on the server by default and push `use client` to leaves; stream slow parts with Suspense.
- Split heavy, rarely used views (charts, editors) with dynamic import.
- Size images, set priority on the LCP image and lazy load the rest.

## Report
List each finding with evidence, the change, and the before and after number. Revert changes that did not move the measurement.
