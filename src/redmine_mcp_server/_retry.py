"""Retrying python-redmine engine for transient failures.

``RetryingSyncEngine`` overrides the single request choke point in
python-redmine's ``SyncEngine`` to retry transient failures with
exponential backoff and jitter, before ``process_response`` converts
status codes into redminelib exceptions.

Retry policy (deliberately conservative):

- ``GET``/``HEAD`` (idempotent): retried on 429, 502, 503, 504 and on
  connection/timeout errors.
- All other methods: retried on 429 only. A 429 means the server did
  not process the request, so a retry cannot double-apply a write; a
  timed-out POST, by contrast, may already have been applied, so it is
  never retried.

``Retry-After`` response headers are honored (capped) when numeric.

Tuning via environment (see ``config.Settings``):
- ``REDMINE_RETRY_MAX_ATTEMPTS`` (default 3; 1 disables retries)
- ``REDMINE_RETRY_BACKOFF_SECONDS`` (default 0.5)
"""

import logging
import random
import time

import requests
from redminelib.engines.sync import SyncEngine

from .config import get_settings

logger = logging.getLogger("redmine_mcp_server")

_RETRY_STATUSES_IDEMPOTENT = frozenset({429, 502, 503, 504})
_RETRY_STATUSES_ALL_METHODS = frozenset({429})
_IDEMPOTENT_METHODS = frozenset({"get", "head"})

# Never sleep longer than this per retry, regardless of Retry-After.
# Kept deliberately small: python-redmine runs synchronously inside async
# tool handlers, so a retry sleep blocks the event loop (and with it every
# concurrent request) for its full duration. The deeper fix -- running
# blocking Redmine calls in a worker thread -- is tracked as follow-up.
_MAX_SLEEP_SECONDS = 5.0


def _sleep_seconds(attempt: int, backoff: float, retry_after: str | None) -> float:
    """Backoff for the given (0-based) attempt, honoring numeric Retry-After."""
    if retry_after:
        try:
            return min(float(retry_after), _MAX_SLEEP_SECONDS)
        except ValueError:
            pass
    # Full jitter on exponential backoff.
    return min(backoff * (2**attempt) * (0.5 + random.random()), _MAX_SLEEP_SECONDS)


class RetryingSyncEngine(SyncEngine):
    """SyncEngine with method-aware retries for transient failures."""

    def request(self, method, url, headers=None, params=None, data=None):
        settings = get_settings()
        attempts = max(1, settings.redmine_retry_max_attempts)
        backoff = settings.redmine_retry_backoff_seconds
        retry_statuses = (
            _RETRY_STATUSES_IDEMPOTENT
            if method.lower() in _IDEMPOTENT_METHODS
            else _RETRY_STATUSES_ALL_METHODS
        )
        kwargs = self.construct_request_kwargs(method, headers, params, data)

        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                response = self.session.request(method, url, **kwargs)
            except (requests.ConnectionError, requests.Timeout) as exc:
                # Connection errors are only safe to retry for idempotent
                # methods: a broken pipe mid-POST may have been applied.
                if method.lower() not in _IDEMPOTENT_METHODS:
                    raise
                last_exc = exc
                if attempt == attempts - 1:
                    raise
                delay = _sleep_seconds(attempt, backoff, None)
                logger.warning(
                    "Redmine request %s failed (%s); retry %d/%d in %.1fs",
                    method.upper(),
                    type(exc).__name__,
                    attempt + 1,
                    attempts - 1,
                    delay,
                )
                time.sleep(delay)
                continue

            if response.status_code in retry_statuses and attempt < attempts - 1:
                delay = _sleep_seconds(
                    attempt, backoff, response.headers.get("Retry-After")
                )
                logger.warning(
                    "Redmine returned %d for %s; retry %d/%d in %.1fs",
                    response.status_code,
                    method.upper(),
                    attempt + 1,
                    attempts - 1,
                    delay,
                )
                time.sleep(delay)
                continue

            return self.process_response(response)

        raise last_exc  # pragma: no cover - loop always returns or raises
