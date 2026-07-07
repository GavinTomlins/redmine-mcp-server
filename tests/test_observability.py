"""Tests for logging correlation, redaction, JSON format, and tool logging."""

import json
import logging

import pytest
from fastmcp import Client, FastMCP

from redmine_mcp_server._logging import (
    JsonFormatter,
    RedactionFilter,
    RequestContextFilter,
    request_id_var,
)
from redmine_mcp_server._tool_logging import ToolLoggingMiddleware


def _record(msg, args=()):
    return logging.LogRecord(
        name="redmine_mcp_server",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=msg,
        args=args,
        exc_info=None,
    )


@pytest.mark.unit
class TestRequestContextFilter:
    def test_stamps_default_request_id(self):
        record = _record("hello")
        RequestContextFilter().filter(record)
        assert record.request_id == "-"

    def test_stamps_bound_request_id(self):
        token = request_id_var.set("req-123")
        try:
            record = _record("hello")
            RequestContextFilter().filter(record)
            assert record.request_id == "req-123"
        finally:
            request_id_var.reset(token)


@pytest.mark.unit
class TestRedactionFilter:
    def test_scrubs_api_key_from_message(self):
        record = _record("failed: https://r.example.com?key=abcd1234secret")
        RedactionFilter().filter(record)
        assert "abcd1234secret" not in record.getMessage()

    def test_plain_message_untouched(self):
        record = _record("tool=list_redmine_issues status=ok")
        RedactionFilter().filter(record)
        assert record.getMessage() == "tool=list_redmine_issues status=ok"

    def test_filter_never_raises_when_scrubber_fails(self, monkeypatch):
        """Regression (#startup-crash): the filter runs inside every
        logger call, including logs emitted while _client is still
        mid-import; a raising filter crashes the importing caller."""
        monkeypatch.setattr(
            "redmine_mcp_server._errors._scrub_error_message",
            lambda m: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        record = _record("hello")
        assert RedactionFilter().filter(record) is True
        assert record.getMessage() == "hello"

    def test_scrubber_tolerates_partially_imported_client(self, monkeypatch):
        """_scrub_error_message must not assume _client finished importing
        (its module-level REDMINE_API_KEY may not be assigned yet)."""
        from redmine_mcp_server import _client
        from redmine_mcp_server._errors import _scrub_error_message

        monkeypatch.delattr(_client, "REDMINE_API_KEY")
        assert isinstance(_scrub_error_message("some message"), str)


@pytest.mark.unit
class TestJsonFormatter:
    def test_emits_valid_json_with_fields(self):
        record = _record("hello %s", ("world",))
        RequestContextFilter().filter(record)
        payload = json.loads(JsonFormatter().format(record))
        assert payload["message"] == "hello world"
        assert payload["level"] == "INFO"
        assert payload["request_id"] == "-"
        assert "timestamp" in payload


@pytest.mark.unit
class TestToolLoggingMiddleware:
    @pytest.fixture
    def server(self):
        mcp = FastMCP("test")
        mcp.add_middleware(ToolLoggingMiddleware())

        @mcp.tool()
        async def ok_tool() -> dict:
            return {"fine": True}

        @mcp.tool()
        async def failing_tool() -> dict:
            return {"error": "nope", "code": "SERVER_ERROR"}

        return mcp

    @pytest.mark.asyncio
    async def test_logs_success_with_latency(self, server, caplog):
        with caplog.at_level(logging.INFO, logger="redmine_mcp_server.tools"):
            async with Client(server) as client:
                await client.call_tool("ok_tool", {})
        line = next(m for m in caplog.messages if "tool=ok_tool" in m)
        assert "status=ok" in line
        assert "duration_ms=" in line

    @pytest.mark.asyncio
    async def test_logs_error_result_as_error(self, server, caplog):
        # Without the signaling middleware in this fixture the envelope is
        # not marked; add it to exercise the error status path.
        from redmine_mcp_server._tool_error_middleware import (
            ErrorEnvelopeSignalingMiddleware,
        )

        server.add_middleware(ErrorEnvelopeSignalingMiddleware())
        with caplog.at_level(logging.INFO, logger="redmine_mcp_server.tools"):
            async with Client(server) as client:
                await client.call_tool("failing_tool", {}, raise_on_error=False)
        line = next(m for m in caplog.messages if "tool=failing_tool" in m)
        assert "status=error" in line
