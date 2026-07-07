# 0006. Resilience: method-aware retries and legacy-only metadata caching

## Status

Accepted

## Context

Redmine instances rate-limit (429), restart, and sit behind flaky
reverse proxies (502/503/504). Agents also fetch the same
instance-global metadata (trackers, statuses, priorities, roles,
time-entry activities) at the start of nearly every session. Blind
retries risk double-applying writes; blind caching risks serving one
user's view of data to another.

## Decision

**Retries** — `RetryingSyncEngine` (`src/redmine_mcp_server/_retry.py`)
overrides python-redmine's single request choke point with a
deliberately conservative, method-aware policy:

- `GET`/`HEAD` (idempotent): retried on 429, 502, 503, 504 and on
  connection/timeout errors.
- All other methods: retried on **429 only** — a 429 means the server
  did not process the request, so a retry cannot double-apply a write.
  A timed-out POST may already have been applied and is never retried.
- Exponential backoff with full jitter, numeric `Retry-After` honored,
  both capped at 15s per sleep. Tunable via
  `REDMINE_RETRY_MAX_ATTEMPTS` (default 3; 1 disables) and
  `REDMINE_RETRY_BACKOFF_SECONDS` (default 0.5).

**Metadata cache** — `_metadata_cache`
(`src/redmine_mcp_server/_metadata_cache.py`) is a process-local TTL
cache (`REDMINE_METADATA_CACHE_TTL_SECONDS`, default 300; 0 disables)
for instance-global metadata. It applies **only in single-identity
legacy auth mode**: in OAuth and legacy-per-user modes every request
carries its own identity, and sharing a cache across identities could
mask per-user permission failures, so those modes always fetch live.
Values are deep-copied in and out so callers can mutate results; fetch
errors propagate and are never cached.

## Consequences

- Transient Redmine hiccups no longer surface as tool errors for reads,
  and rate-limited writes recover safely.
- Non-429 write failures still surface immediately — callers (or the
  agent) decide whether to re-attempt, since only they know whether the
  operation applied.
- Metadata lookups hit Redmine at most once per TTL window per process
  in legacy mode; multi-user modes trade repeat fetches for correct
  per-identity permission behavior.
- The cache is process-local: scaled-out instances each warm their own,
  and invalidation is by restart (or `invalidate()` in tests).
