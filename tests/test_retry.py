"""Tests for the retrying python-redmine engine (_retry.py)."""

from unittest.mock import MagicMock

import pytest
import requests
from redminelib import exceptions as redmine_exceptions

from redmine_mcp_server._retry import RetryingSyncEngine


def _response(status=200, headers=None, payload=None):
    resp = MagicMock()
    resp.status_code = status
    resp.headers = headers or {}
    resp.history = []
    resp.content = b'{"ok": true}'
    resp.json.return_value = payload if payload is not None else {"ok": True}
    return resp


@pytest.fixture
def engine(monkeypatch):
    # No real sleeping in tests.
    sleeps = []
    monkeypatch.setattr(
        "redmine_mcp_server._retry.time.sleep", lambda s: sleeps.append(s)
    )
    eng = RetryingSyncEngine()
    eng.session = MagicMock()
    eng.sleeps = sleeps
    return eng


@pytest.mark.unit
class TestRetryingSyncEngine:
    def test_get_retries_429_then_succeeds(self, engine):
        engine.session.request.side_effect = [_response(429), _response(200)]
        result = engine.request("get", "https://r.example.com/x.json")
        assert result == {"ok": True}
        assert engine.session.request.call_count == 2

    def test_get_retries_503_then_succeeds(self, engine):
        engine.session.request.side_effect = [_response(503), _response(200)]
        result = engine.request("get", "https://r.example.com/x.json")
        assert result == {"ok": True}
        assert engine.session.request.call_count == 2

    def test_post_does_not_retry_503(self, engine):
        engine.session.request.side_effect = [_response(503)]
        with pytest.raises(redmine_exceptions.UnknownError):
            engine.request("post", "https://r.example.com/x.json")
        assert engine.session.request.call_count == 1

    def test_post_retries_429(self, engine):
        # 429 means the request was not processed, so writes may retry.
        engine.session.request.side_effect = [_response(429), _response(201)]
        result = engine.request("post", "https://r.example.com/x.json")
        assert result == {"ok": True}
        assert engine.session.request.call_count == 2

    def test_get_retries_connection_error(self, engine):
        engine.session.request.side_effect = [
            requests.ConnectionError("boom"),
            _response(200),
        ]
        result = engine.request("get", "https://r.example.com/x.json")
        assert result == {"ok": True}
        assert engine.session.request.call_count == 2

    def test_post_does_not_retry_connection_error(self, engine):
        engine.session.request.side_effect = requests.ConnectionError("boom")
        with pytest.raises(requests.ConnectionError):
            engine.request("post", "https://r.example.com/x.json")
        assert engine.session.request.call_count == 1

    def test_exhausted_attempts_surface_final_status(self, engine):
        engine.session.request.side_effect = [_response(429)] * 3
        with pytest.raises(redmine_exceptions.UnknownError):
            engine.request("get", "https://r.example.com/x.json")
        assert engine.session.request.call_count == 3

    def test_attempts_env_of_one_disables_retries(self, engine, monkeypatch):
        monkeypatch.setenv("REDMINE_RETRY_MAX_ATTEMPTS", "1")
        engine.session.request.side_effect = [_response(429)]
        with pytest.raises(redmine_exceptions.UnknownError):
            engine.request("get", "https://r.example.com/x.json")
        assert engine.session.request.call_count == 1

    def test_retry_after_header_is_honored(self, engine):
        engine.session.request.side_effect = [
            _response(429, headers={"Retry-After": "2"}),
            _response(200),
        ]
        engine.request("get", "https://r.example.com/x.json")
        assert engine.sleeps == [2.0]

    def test_success_path_makes_single_call(self, engine):
        engine.session.request.side_effect = [_response(200)]
        result = engine.request("get", "https://r.example.com/x.json")
        assert result == {"ok": True}
        assert engine.session.request.call_count == 1
        assert engine.sleeps == []
