---
id: caching-strategy
name: Caching Strategy
description: Decide what to cache, where, for how long and how to invalidate it, without serving stale or another user's data. Use when adding Redis, HTTP caching or memoisation.
kind: skill
triggers_positive:
  - cache these expensive results in Redis
  - set the right Cache-Control headers
  - users see stale data after updating
  - how should we invalidate the cache
  - one user saw another user's data from the CDN
  - stop the stampede when the key expires
  - memoize this costly computation
triggers_negative:
  - Do NOT route here if the query itself should be made faster with an index (that is query optimisation).
  - Do NOT route here if the issue is React re-rendering (that is React performance work).
  - Do NOT route here if the cache in question is the CI or Docker build cache.
file_signals: ["*.py", "*.ts", "*.js", "nginx.conf", "redis.conf"]
verification_rules:
  - id: unbounded-lru
    type: regex
    pattern: |-
      @(?:functools\.)?lru_cache\(\s*maxsize\s*=\s*None\s*\)
    files: ["*.py"]
    message: Unbounded cache grows without limit. Set maxsize, unless the key space is small and fixed.
    severity: warning
    bad_example: '@lru_cache(maxsize=None)'
    good_example: '@lru_cache(maxsize=1024)'
  - id: redis-set-no-ttl
    type: regex
    pattern: |-
      \b(?:redis|cache|redis_client)\.set\(\s*[^,()\n]{1,80},\s*[^,()\n]{1,80}\)
    files: ["*.py", "*.ts", "*.js"]
    message: Entry with no expiry. Give it a TTL so a missed invalidation heals.
    severity: warning
    bad_example: 'redis.set(key, value)'
    good_example: 'redis.set(key, value, ex=300)'
  - id: public-cache-private-route
    type: regex
    flags: i
    pattern: |-
      Cache-Control["']?\s*[,:=]\s*["'][^"'\n]{0,100}\bpublic\b
    files: ["*auth*.py", "*account*.py", "*auth*.ts", "*account*.ts"]
    message: Publicly cacheable response in an account module. Use private or no-store.
    severity: error
    bad_example: '"Cache-Control": "public, max-age=60"'
    good_example: '"Cache-Control": "private, no-store"'
---
# Caching Strategy

A cache trades correctness for speed. Write down how stale each value may be before adding it.

## Should it be cached
Measure the cost and the read to write ratio. Fix an obviously bad query or computation first. If hits will be rare, or staleness is unacceptable, do not cache.

## Keys
Include everything that changes the result: tenant, user or role, locale, query parameters and a schema version. A missing part of the key is how one person receives another's data. Do not share cache entries for authorised responses.

## Freshness
- Give every entry a TTL as a safety net.
- On writes, delete the affected keys after the database commit; prefer versioned keys where one write touches many entries.
- For HTTP, use `private` or `no-store` for personal data, ETags for revalidation, and long immutable lifetimes only for content-hashed assets.

## Load behaviour
Prevent stampedes with a per-key lock or request coalescing, add jitter to TTLs, and consider serving stale while refreshing. Cache negative results briefly. The system must still work, slower, when the cache is down: short timeouts and a fallback to the source.

## Verify
Test miss, hit, write then read, expiry and cache outage. Record hit rate and latency before and after, and name who would notice if the value were stale.

## Common traps
- Caching errors or empty results from a failed source for the full TTL.
- Repopulating a key with a value read before the write committed.
- In-process caches that differ between replicas and confuse debugging.
- Serialised objects that break when a deploy changes their shape.
