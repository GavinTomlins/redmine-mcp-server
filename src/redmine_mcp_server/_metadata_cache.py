"""Process-local TTL cache for instance-global Redmine metadata.

Trackers, issue statuses, priorities, roles, and time-entry activities
are global to a Redmine instance and change rarely, yet agents fetch
them at the start of nearly every session. This cache keeps those
lookups from hitting Redmine more than once per TTL window.

Caching applies **only in single-identity legacy auth mode**. In OAuth
and legacy-per-user modes each request carries its own identity, and
even instance-global data is fetched through that identity -- sharing a
cache across identities could mask per-user permission failures, so
those modes always fetch live.

Tuning: ``REDMINE_METADATA_CACHE_TTL_SECONDS`` (default 300; 0 disables).
Values are deep-copied on the way in and out so callers can mutate
results safely.
"""

import copy
import os
import time
from typing import Any, Callable, Dict, Tuple, TypeVar

from fastmcp.server.dependencies import get_access_token

from .config import get_settings

T = TypeVar("T")

_cache: Dict[str, Tuple[float, Any]] = {}


def _cacheable() -> bool:
    if os.environ.get("REDMINE_AUTH_MODE", "legacy").lower() != "legacy":
        return False
    try:
        token = get_access_token()
    except Exception:
        token = None
    return token is None


def get_or_fetch(key: str, fetch: Callable[[], T]) -> T:
    """Return the cached value for ``key`` or fetch, store, and return it.

    ``fetch`` errors propagate to the caller and are never cached.
    """
    ttl = get_settings().redmine_metadata_cache_ttl_seconds
    if ttl <= 0 or not _cacheable():
        return fetch()

    now = time.monotonic()
    hit = _cache.get(key)
    if hit is not None and now - hit[0] < ttl:
        return copy.deepcopy(hit[1])

    value = fetch()
    _cache[key] = (now, copy.deepcopy(value))
    return value


def invalidate() -> None:
    """Drop all cached metadata (tests; operators via server restart)."""
    _cache.clear()
