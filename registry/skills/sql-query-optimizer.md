---
id: sql-query-optimizer
name: SQL Query Optimizer
description: Diagnose and speed up slow SQL queries using execution plans, indexes and rewrites. Use when a database query, report or ORM call is slow or uses too much load.
kind: skill
triggers_positive:
  - this query takes forever to run
  - which index should I add for this lookup
  - read this EXPLAIN ANALYZE output
  - our report SQL times out in production
  - fix the N+1 queries from the ORM
  - rewrite this join so it is faster
  - database CPU spikes when the dashboard loads
triggers_negative:
  - Do NOT route here if the task is changing a table schema on a live database (that is migration safety).
  - Do NOT route here if the fix is to cache results instead of changing the query (that is caching strategy).
  - Do NOT route here if the concern is SQL injection (that is API hardening).
  - Do NOT route here if the job is a batch ETL pipeline's data correctness (that is data pipeline quality).
file_signals: ["*.sql", "schema.prisma", "models.py", "*.db"]
verification_rules:
  - id: select-star
    type: regex
    flags: i
    pattern: |-
      \bSELECT\s+\*\s+FROM\b
    files: ["*.sql"]
    message: SELECT * reads columns nobody needs and blocks index-only scans. List the columns.
    severity: warning
    bad_example: 'SELECT * FROM orders;'
    good_example: 'SELECT id, total FROM orders;'
  - id: leading-wildcard-like
    type: regex
    flags: i
    pattern: |-
      \bI?LIKE\s+'%
    files: ["*.sql"]
    message: A leading % cannot use a B-tree index. Consider a trigram or full-text index.
    severity: warning
    bad_example: "SELECT id FROM users WHERE name LIKE '%son';"
    good_example: "SELECT id FROM users WHERE name LIKE 'son%';"
  - id: not-in-subquery
    type: regex
    flags: i
    pattern: |-
      \bNOT\s+IN\s*\(\s*SELECT\b
    files: ["*.sql"]
    message: NOT IN with a subquery breaks on NULLs and plans poorly. Use NOT EXISTS.
    severity: warning
    bad_example: 'WHERE id NOT IN (SELECT user_id FROM bans)'
    good_example: 'WHERE NOT EXISTS (SELECT 1 FROM bans b WHERE b.user_id = u.id)'
  - id: order-by-random
    type: regex
    flags: i
    pattern: |-
      \bORDER\s+BY\s+(?:RAND|RANDOM|NEWID)\s*\(
    files: ["*.sql"]
    message: Sorting the whole table to sample it. Pick by key range or use TABLESAMPLE.
    severity: warning
    bad_example: 'SELECT id FROM ads ORDER BY random() LIMIT 1;'
    good_example: 'SELECT id FROM ads WHERE id >= :pick ORDER BY id LIMIT 1;'
  - id: delete-without-where
    type: regex
    flags: im
    pattern: |-
      ^[ \t]*DELETE\s+FROM\s+[\w."]+\s*;
    files: ["*.sql"]
    message: DELETE with no WHERE removes every row. Add a predicate, or use TRUNCATE deliberately.
    severity: error
    bad_example: 'DELETE FROM sessions;'
    good_example: 'DELETE FROM sessions WHERE expires_at < now();'
  - id: update-without-where
    type: regex
    flags: im
    pattern: |-
      ^[ \t]*UPDATE\s+[\w."]+\s+SET\s+(?:(?!\bWHERE\b)[^;]){0,500};
    files: ["*.sql"]
    message: UPDATE with no WHERE rewrites every row. Add a predicate (WHERE true if intended).
    severity: error
    bad_example: 'UPDATE users SET plan = ''free'';'
    good_example: 'UPDATE users SET plan = ''free'' WHERE trial_ended;'
---
# SQL Query Optimizer

Measure before changing anything. A guess without a plan is usually an index nobody uses.

## Get the facts
Identify the database and version, the exact statement with realistic parameters, table row counts and existing indexes. Run the plan with actual timings (`EXPLAIN (ANALYZE, BUFFERS)` on PostgreSQL, `EXPLAIN ANALYZE` on MySQL). ANALYZE executes the statement, so wrap writes in a transaction you roll back, and do not run it blindly against production.

## Read the plan
- Compare estimated and actual rows. A tenfold gap points to stale statistics or correlated columns; fix that first.
- A sequential scan is correct when most rows are needed. It is a problem when a filter discards almost everything.
- Nested loops over a large outer set, sorts spilling to disk and repeated subplans are the usual costs.

## Index design
Order composite indexes as equality columns, then the range or sort column. Add included columns for index-only reads on hot paths. Use partial indexes for common filters such as open orders. Every index slows writes, so drop duplicates and unused ones.

## Rewrites that pay
- Keep predicates sargable: compare the bare column, not a function of it, or index the expression.
- Replace correlated subqueries with joins or window functions; use EXISTS for presence tests.
- Page with keyset (`WHERE id > :last`) instead of large OFFSET.
- Filter and aggregate before joining when it shrinks the input.
- For ORMs, find N+1 loops in the query log and load the relation with a join or a single IN query.

## Finish
Show the plan and timing before and after, note the write cost of any new index, and confirm the result set is identical, including NULL and duplicate handling.
