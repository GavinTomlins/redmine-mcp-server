"""Tests for ErrorEnvelopeSignalingMiddleware (MCP-native error results).

Tool bodies report failures by returning ``{"error", "code", "hint"}``
dicts. The signaling middleware flips MCP's ``isError`` flag on such
results so clients can detect failure structurally, while the envelope
(with its ``code`` and ``hint``) stays available as structured content.
"""

from typing import Any, Dict, List, Union

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from redmine_mcp_server._tool_error_middleware import (
    ErrorEnvelopeSignalingMiddleware,
    _extract_error_envelope,
)


@pytest.fixture
def server():
    mcp = FastMCP("test")
    mcp.add_middleware(ErrorEnvelopeSignalingMiddleware())

    @mcp.tool()
    async def failing_tool() -> Dict[str, Any]:
        return {
            "error": "Issue 999 not found",
            "code": "RESOURCE_NOT_FOUND",
            "hint": "Check the issue id.",
        }

    @mcp.tool()
    async def ok_tool() -> Dict[str, Any]:
        return {"issue": {"id": 1, "subject": "fine"}}

    @mcp.tool()
    async def wrapped_failing_tool() -> Union[List[Dict[str, Any]], Dict[str, Any]]:
        # Union return type => output schema uses x-fastmcp-wrap-result,
        # so the envelope arrives under a single "result" key.
        return {"error": "boom", "code": "SERVER_ERROR"}

    @mcp.tool()
    async def wrapped_ok_tool() -> Union[List[Dict[str, Any]], Dict[str, Any]]:
        return [{"id": 1}]

    return mcp


class TestEnvelopeDetection:
    def test_flat_envelope(self):
        assert _extract_error_envelope({"error": "x", "code": "Y"}) is not None

    def test_wrapped_envelope(self):
        assert _extract_error_envelope({"result": {"error": "x"}}) is not None

    def test_success_shapes(self):
        assert _extract_error_envelope({"issue": {"id": 1}}) is None
        assert _extract_error_envelope({"result": [1, 2]}) is None
        assert _extract_error_envelope(None) is None
        assert _extract_error_envelope([{"error": "x"}]) is None

    def test_empty_or_non_string_error_is_not_envelope(self):
        assert _extract_error_envelope({"error": ""}) is None
        assert _extract_error_envelope({"error": None}) is None
        assert _extract_error_envelope({"error": {"nested": True}}) is None


class TestErrorEnvelopeSignaling:
    @pytest.mark.asyncio
    async def test_envelope_result_is_marked_as_error(self, server):
        async with Client(server) as client:
            result = await client.call_tool("failing_tool", {}, raise_on_error=False)

        assert result.is_error is True
        # Envelope content is preserved for the agent.
        assert result.structured_content["code"] == "RESOURCE_NOT_FOUND"
        assert result.structured_content["hint"] == "Check the issue id."

    @pytest.mark.asyncio
    async def test_client_default_raises_tool_error(self, server):
        async with Client(server) as client:
            with pytest.raises(ToolError):
                await client.call_tool("failing_tool", {})

    @pytest.mark.asyncio
    async def test_success_result_untouched(self, server):
        async with Client(server) as client:
            result = await client.call_tool("ok_tool", {})

        assert result.is_error is False
        assert result.structured_content == {"issue": {"id": 1, "subject": "fine"}}

    @pytest.mark.asyncio
    async def test_wrapped_envelope_is_marked_as_error(self, server):
        async with Client(server) as client:
            result = await client.call_tool(
                "wrapped_failing_tool", {}, raise_on_error=False
            )

        assert result.is_error is True

    @pytest.mark.asyncio
    async def test_wrapped_success_untouched(self, server):
        async with Client(server) as client:
            result = await client.call_tool("wrapped_ok_tool", {})

        assert result.is_error is False
        assert result.data == [{"id": 1}]


class TestRealServerIntegration:
    """The production server must signal envelopes from real tools."""

    @pytest.mark.asyncio
    async def test_plugin_disabled_envelope_is_error(self, monkeypatch):
        from redmine_mcp_server import tools  # noqa: F401
        from redmine_mcp_server import server as _server
        from redmine_mcp_server.server import apply_tool_visibility

        # Expose the checklist tool but leave the plugin flag off: the
        # call-time guard returns its "plugin not enabled" envelope,
        # which must surface as an MCP error result.
        monkeypatch.setenv("REDMINE_CHECKLISTS_ENABLED", "true")
        apply_tool_visibility()
        monkeypatch.setenv("REDMINE_CHECKLISTS_ENABLED", "false")
        try:
            async with Client(_server.mcp) as client:
                result = await client.call_tool(
                    "get_checklist", {"issue_id": 1}, raise_on_error=False
                )
        finally:
            monkeypatch.delenv("REDMINE_CHECKLISTS_ENABLED", raising=False)
            apply_tool_visibility()

        assert result.is_error is True
        assert "REDMINE_CHECKLISTS_ENABLED" in result.structured_content["error"]
