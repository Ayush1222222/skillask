---
id: python-async-correctness
name: Python Async Correctness
description: Fix and write asyncio code without blocked event loops, lost tasks, leaked connections or unbounded concurrency. Use for async Python services and concurrency bugs.
kind: skill
triggers_positive:
  - our asyncio service freezes under load
  - convert these calls to async await
  - run these API requests concurrently
  - coroutine was never awaited warning
  - background tasks silently disappear
  - handle cancellation and timeouts properly
  - limit how many requests run at once
triggers_negative:
  - Do NOT route here if the code is synchronous and only needs restructuring (that is Python refactoring).
  - Do NOT route here if the async code is JavaScript or TypeScript.
  - Do NOT route here if the task is securing endpoints (that is API hardening).
file_signals: ["*.py", "pyproject.toml", "requirements.txt"]
verification_rules:
  - id: blocking-sleep
    type: python_ast
    check: async_blocking_sleep
    files: ["*.py"]
    message: time.sleep inside async code stalls the event loop. Use await asyncio.sleep.
    severity: error
    bad_example: |-
      import time
      async def poll():
          time.sleep(1)
    good_example: |-
      import asyncio
      async def poll():
          await asyncio.sleep(1)
  - id: http-no-timeout
    type: python_ast
    check: http_call_without_timeout
    files: ["*.py"]
    message: Outbound HTTP call without a timeout can hang forever.
    severity: warning
    bad_example: |-
      import requests
      requests.get(url)
    good_example: |-
      import requests
      requests.get(url, timeout=5)
  - id: discarded-task
    type: regex
    flags: m
    pattern: |-
      ^[ \t]*asyncio\.(?:create_task|ensure_future)\(
    files: ["*.py"]
    message: Task reference discarded, so it can be garbage collected and errors vanish. Keep it or use a TaskGroup.
    severity: warning
    bad_example: '    asyncio.create_task(send(mail))'
    good_example: '    task = asyncio.create_task(send(mail))'
  - id: deprecated-get-event-loop
    type: regex
    pattern: |-
      \basyncio\.get_event_loop\(\)\.run_until_complete\(
    files: ["*.py"]
    message: Use asyncio.run for the entry point.
    severity: warning
    bad_example: 'asyncio.get_event_loop().run_until_complete(main())'
    good_example: 'asyncio.run(main())'
---
# Python Async Correctness

One blocking call in a coroutine delays every request on that loop. Concurrency also multiplies failure modes, so give each task an owner, a limit and a deadline.

## Find the blockers
Look for sync HTTP and database drivers, file and subprocess calls, `time.sleep`, and CPU-heavy loops inside `async def`. Replace with async libraries, or move to `asyncio.to_thread` (I/O) or a process pool (CPU). Run with asyncio debug mode to log slow callbacks.

## Structure
- Use `asyncio.TaskGroup` for related work, so one failure cancels the rest and errors surface.
- Use `gather` only when you have decided what partial failure means.
- Bound fan-out with a semaphore or a fixed number of workers reading a bounded queue.
- Wrap external waits in `asyncio.timeout`.

## Cancellation
`CancelledError` must propagate. Clean up in `finally` or `async with`, and do not swallow it in a broad handler. On shutdown, stop accepting work, drain with a deadline, then cancel.

## Shared state
Any `await` is a point where others can run. Guard read-modify-write sequences with a lock, and never hold a threading lock across an await. Reuse one client or pool per process and close it on exit.

## Verify
Test timeouts, cancellation and a slow dependency, not only success. Measure concurrency (total time for N calls) before claiming an improvement.

## Common traps
- Creating a client or queue at import time, bound to the wrong loop.
- A timeout that cancels the waiter but leaves the underlying work running.
- `gather` raising on the first error while siblings keep running unobserved.
- Async generators left unclosed when the consumer stops early.
