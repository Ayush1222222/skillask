---
id: typescript-strictness
name: TypeScript Strictness
description: Remove any, unsafe casts and suppressed errors, and tighten TypeScript types and compiler settings. Use when fixing type errors or raising type safety in a TypeScript codebase.
kind: skill
triggers_positive:
  - fix these TypeScript compile errors
  - get rid of all the any types
  - turn on strict mode in tsconfig
  - type this API response properly
  - why does the compiler reject this generic
  - model these states with a discriminated union
  - remove the ts-ignore comments
triggers_negative:
  - Do NOT route here if the problem is runtime rendering speed (that is React performance work).
  - Do NOT route here if the project is plain Python or plain JavaScript with no types wanted.
  - Do NOT route here if the task is visual styling of components (that is frontend UI work).
file_signals: ["tsconfig.json", "*.ts", "*.tsx"]
verification_rules:
  - id: ts-ignore
    type: regex
    pattern: |-
      //\s*@ts-(?:ignore|nocheck)\b
    files: ["*.ts", "*.tsx"]
    message: Type error suppressed. Fix the type, or use @ts-expect-error with a reason.
    severity: error
    bad_example: '// @ts-ignore'
    good_example: '// @ts-expect-error upstream type omits retry option'
  - id: explicit-any
    type: regex
    pattern: |-
      (?::\s*|\bas\s+)any\b(?=\s*(?:[;,)=\]>|\[{]|$))
    flags: m
    files: ["*.ts", "*.tsx"]
    message: any disables checking. Use a real type, or unknown and narrow it.
    severity: warning
    bad_example: 'function load(data: any) {}'
    good_example: 'function load(data: unknown) {}'
  - id: double-cast
    type: regex
    pattern: |-
      \bas\s+(?:unknown|any)\s+as\s+
    files: ["*.ts", "*.tsx"]
    message: Double cast forces an unrelated type. Validate and narrow instead.
    severity: warning
    bad_example: 'const u = raw as unknown as User;'
    good_example: 'const u = UserSchema.parse(raw);'
  - id: strict-off
    type: regex
    pattern: |-
      "(?:strict|noImplicitAny|strictNullChecks)"\s*:\s*false
    files: ["tsconfig.json", "tsconfig.*.json"]
    message: Strictness disabled. Keep it on and fix errors file by file.
    severity: error
    bad_example: '"strict": false'
    good_example: '"strict": true'
  - id: async-foreach
    type: regex
    pattern: |-
      \.forEach\(\s*async\b
    files: ["*.ts", "*.tsx", "*.js"]
    message: forEach ignores the returned promises. Use for...of or await Promise.all(map).
    severity: error
    bad_example: 'ids.forEach(async (id) => save(id));'
    good_example: 'await Promise.all(ids.map((id) => save(id)));'
---
# TypeScript Strictness

Types are only useful if they are true. A cast or suppression moves the failure to production.

## Approach
Run the type checker first and group errors by cause; one wrong declaration often produces dozens. Fix from the source of the type outward. Do not silence a message you have not understood.

## Boundaries
Data from the network, storage, environment or user input is `unknown`. Parse it with a schema (Zod, Valibot) or a type guard, and derive the static type from the schema so they cannot drift.

## Modelling
- Replace groups of optional fields and booleans with a discriminated union, so impossible states cannot be written.
- End a switch over a union with a `never` check for exhaustiveness.
- Use `satisfies` to check a literal without widening it.
- Keep generics only where they relate an input to an output.
- Prefer `readonly` for data you do not mutate.

## Compiler
Enable `strict`, and consider `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes`. On a large codebase, tighten one flag at a time or by directory with project references, keeping the build green.

## Verify
Run the type checker and the tests. Report the error count before and after and list any remaining escape hatch with the reason it stays.

## Common traps
- Non-null assertions used where a real check is needed.
- Index access assumed to always return a value.
- Hand-written types for a generated API that drift on the next release.
- Optional properties used to mean two different states.
