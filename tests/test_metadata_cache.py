"""Tests for the instance-global metadata TTL cache (_metadata_cache.py)."""

from unittest.mock import MagicMock, patch

import pytest

from redmine_mcp_server import _metadata_cache


@pytest.mark.unit
class TestGetOrFetch:
    def test_caches_within_ttl(self, monkeypatch):
        monkeypatch.delenv("REDMINE_AUTH_MODE", raising=False)
        fetch = MagicMock(side_effect=[["a"], ["b"]])
        assert _metadata_cache.get_or_fetch("k", fetch) == ["a"]
        assert _metadata_cache.get_or_fetch("k", fetch) == ["a"]
        assert fetch.call_count == 1

    def test_expires_after_ttl(self, monkeypatch):
        fetch = MagicMock(side_effect=[["a"], ["b"]])
        clock = iter([100.0, 500.0, 500.0])
        with patch(
            "redmine_mcp_server._metadata_cache.time.monotonic",
            side_effect=lambda: next(clock),
        ):
            assert _metadata_cache.get_or_fetch("k", fetch) == ["a"]
            assert _metadata_cache.get_or_fetch("k", fetch) == ["b"]
        assert fetch.call_count == 2

    def test_ttl_zero_disables_caching(self, monkeypatch):
        monkeypatch.setenv("REDMINE_METADATA_CACHE_TTL_SECONDS", "0")
        fetch = MagicMock(side_effect=[["a"], ["b"]])
        assert _metadata_cache.get_or_fetch("k", fetch) == ["a"]
        assert _metadata_cache.get_or_fetch("k", fetch) == ["b"]

    def test_non_legacy_auth_mode_never_caches(self, monkeypatch):
        monkeypatch.setenv("REDMINE_AUTH_MODE", "oauth")
        fetch = MagicMock(side_effect=[["a"], ["b"]])
        assert _metadata_cache.get_or_fetch("k", fetch) == ["a"]
        assert _metadata_cache.get_or_fetch("k", fetch) == ["b"]

    def test_errors_are_not_cached(self):
        fetch = MagicMock(side_effect=[RuntimeError("boom"), ["ok"]])
        with pytest.raises(RuntimeError):
            _metadata_cache.get_or_fetch("k", fetch)
        assert _metadata_cache.get_or_fetch("k", fetch) == ["ok"]

    def test_cached_value_is_isolated_from_mutation(self):
        fetch = MagicMock(return_value=[{"id": 1}])
        first = _metadata_cache.get_or_fetch("k", fetch)
        first[0]["id"] = 999
        second = _metadata_cache.get_or_fetch("k", fetch)
        assert second == [{"id": 1}]

    def test_invalidate_clears_entries(self):
        fetch = MagicMock(side_effect=[["a"], ["b"]])
        assert _metadata_cache.get_or_fetch("k", fetch) == ["a"]
        _metadata_cache.invalidate()
        assert _metadata_cache.get_or_fetch("k", fetch) == ["b"]
