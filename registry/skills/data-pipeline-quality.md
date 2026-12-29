---
id: data-pipeline-quality
name: Data Pipeline Quality
description: Build ETL and batch jobs that are idempotent, validated and reconcilable, so bad or duplicate data does not slip through. Use for CSV imports, transforms and scheduled data loads.
kind: skill
triggers_positive:
  - import this CSV into our warehouse
  - the nightly ETL produced duplicate rows
  - validate incoming records before loading
  - make the batch job safe to rerun
  - row counts do not match the source
  - clean and transform this dataset with pandas
  - handle late arriving events in the pipeline
triggers_negative:
  - Do NOT route here if the task is altering the database schema (that is migration safety).
  - Do NOT route here if one query is just slow (that is query optimisation).
  - Do NOT route here if the request is a chart or dashboard layout (that is frontend UI work).
file_signals: ["*.csv", "*.parquet", "*.ipynb", "dbt_project.yml", "*.py", "*.sql"]
verification_rules:
  - id: pandas-bad-lines-skipped
    type: regex
    pattern: |-
      \bon_bad_lines\s*=\s*["']skip["']|\berror_bad_lines\s*=\s*False
    files: ["*.py"]
    message: Malformed rows dropped silently. Quarantine them and count them.
    severity: error
    bad_example: 'pd.read_csv(path, on_bad_lines="skip")'
    good_example: 'pd.read_csv(path, on_bad_lines="error")'
  - id: chained-assignment
    type: regex
    pattern: |-
      \bdf\[[^\]\n]{1,80}\]\[[^\]\n]{1,80}\]\s*=(?!=)
    files: ["*.py"]
    message: Chained assignment may write to a copy. Use df.loc[mask, column].
    severity: warning
    bad_example: 'df[df.a > 0]["b"] = 1'
    good_example: 'df.loc[df.a > 0, "b"] = 1'
  - id: iterrows
    type: regex
    pattern: |-
      \.iterrows\(\)
    files: ["*.py"]
    message: Row-by-row loop is slow and drops dtypes. Use vectorised operations or itertuples.
    severity: warning
    bad_example: 'for i, row in df.iterrows():'
    good_example: 'df["total"] = df.qty * df.price'
  - id: production-assert
    type: python_ast
    check: assert_in_production
    files: ["*pipeline*.py", "*etl*.py"]
    message: assert vanishes under -O. Raise an explicit data validation error.
    severity: warning
    bad_example: 'assert len(rows) > 0'
    good_example: |-
      if not rows:
          raise ValueError("empty extract")
---
# Data Pipeline Quality

A pipeline that finishes is not a pipeline that is right. Prove the output matches the input.

## Contract
Define each source: columns, types, units, time zone, key, allowed nulls and expected volume. Read with explicit types and encoding; keep identifiers as strings so leading zeros survive, and money as decimals.

## Idempotence
Rerunning any window must give the same result. Load into staging, then merge on a stable key or replace a whole partition inside one transaction. Never blindly append. Keep raw input unchanged so you can replay.

## Validation
Check schema, uniqueness, ranges and referential links before publishing. Send rejected rows to a quarantine with the reason, and fail the run when rejects pass a threshold.

## Time and joins
Store UTC, decide between event and processing time, and plan for late data with a reprocessing window. Before a join, confirm key uniqueness on the side meant to be unique; fan-out is the usual cause of inflated totals.

## Reconcile
Log rows in, rejected, deduplicated and written, plus a control sum such as total amount, and compare with the source.

## Operate and verify
Checkpoint long jobs, bound memory by chunking, alert on failure and on suspicious emptiness. Test with duplicates, malformed rows, an empty file and a rerun.

## Common traps
- Type inference turning postcodes or ids into numbers.
- Ambiguous day and month order in date strings.
- A filter applied after a left join that silently turns it into an inner join.
- Success reported when the source file was empty or half uploaded.
