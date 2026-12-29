---
id: error-handling-observability
name: Error Handling and Observability
description: Design exception handling, retries, structured logging, metrics and tracing so failures are visible and recoverable. Use when errors are swallowed or production issues are hard to diagnose.
kind: skill
triggers_positive:
  - errors are silently swallowed in this service
  - add structured logging to the worker
  - we cannot tell why requests fail in production
  - retry transient failures with backoff
  - set up tracing across these services
  - replace print statements with real logging
  - what metrics should we alert on
triggers_negative:
  - Do NOT route here if the task is securing endpoints or hiding secrets from attackers (that is API hardening).
  - Do NOT route here if the request is making output friendly for a command-line user (that is CLI design).
  - Do NOT route here if the problem is only a slow query (that is query optimisation).
file_signals: ["*.py", "*.ts", "*.js", "*.go"]
verification_rules:
  - id: swallow-bare
    type: python_ast
    check: bare_except
    files: ["*.py"]
    message: Bare except also traps KeyboardInterrupt. Catch named exceptions.
    severity: error
    bad_example: |-
      try:
          sync()
      except:
          pass
    good_example: |-
      try:
          sync()
      except ConnectionError:
          log.exception("sync failed")
          raise
  - id: except-pass
    type: regex
    pattern: |-
      \bexcept\s+(?:Exception|BaseException)(?:\s+as\s+\w+)?\s*:[ \t]*\n?[ \t]*pass\b
    files: ["*.py"]
    message: Exception discarded silently. Log it, handle it or let it rise.
    severity: warning
    bad_example: 'except Exception: pass'
    good_example: 'except OSError: pass'
  - id: empty-catch
    type: regex
    pattern: |-
      \bcatch\s*(?:\([^)\n]{0,60}\)\s*)?\{\s*\}
    files: ["*.ts", "*.tsx", "*.js"]
    message: Empty catch hides failures. Handle, log or rethrow.
    severity: warning
    bad_example: 'try { save() } catch (e) {}'
    good_example: 'try { save() } catch (e) { log.error(e) }'
  - id: print-in-library
    type: python_ast
    check: print_call
    files: ["*.py"]
    message: print is not logging. Use a logger unless this is intentional program output.
    severity: warning
    bad_example: 'print("failed", err)'
    good_example: 'log.error("failed", exc_info=err)'
---
# Error Handling and Observability

Handle an error where you can do something about it; otherwise add context and let it rise.

## Classify
Expected domain outcomes (not found, invalid input) are part of the interface. Transient faults (timeouts, 503) may be retried. Bugs and broken invariants should fail loudly. Catch the narrowest type and preserve the cause when wrapping.

## Retries
Retry only idempotent operations, with exponential backoff, jitter, a cap on attempts and an overall deadline. Do not stack retries at several layers. Add a circuit breaker or shed load when a dependency stays down.

## Logs
- Structured key-value events, one per meaningful step, with a correlation id.
- Levels mean something: error needs action, warning is degraded, info is business events.
- Log an exception once, at the boundary, with its traceback.
- Never log credentials, tokens or personal data.

## Metrics and traces
For each service record request rate, error rate and latency percentiles; for queues record depth and age. Keep label values bounded. Propagate trace context across process calls. Alert on symptoms users feel, each with a runbook line.

## Verify
Force a failure (bad input, dependency down, timeout) and show the log line, metric and response a person would actually see.

## Common traps
- Returning `None` for both missing and failed, so callers cannot tell them apart.
- Retrying a payment or email send without an idempotency key.
- User ids or full URLs as metric labels, which explodes storage.
- Background workers that die while the process stays healthy.
