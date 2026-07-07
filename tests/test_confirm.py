"""Tests for the opt-in destructive-action confirmation gate (_confirm.py)."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastmcp.server.elicitation import (
    AcceptedElicitation,
    CancelledElicitation,
    DeclinedElicitation,
)

from redmine_mcp_server._confirm import confirm_destructive


@pytest.mark.unit
@pytest.mark.asyncio
class TestConfirmDestructive:
    async def test_disabled_by_default_approves_without_elicitation(self, monkeypatch):
        monkeypatch.delenv("REDMINE_MCP_CONFIRM_DESTRUCTIVE", raising=False)
        ctx = MagicMock()
        assert await confirm_destructive(ctx, "delete X") is None
        ctx.elicit.assert_not_called()

    async def test_no_context_rejects_by_default(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_CONFIRM_DESTRUCTIVE", "true")
        result = await confirm_destructive(None, "delete X")
        assert result["code"] == "CONFIRMATION_UNAVAILABLE"

    async def test_no_context_headless_approve_policy(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_CONFIRM_DESTRUCTIVE", "true")
        monkeypatch.setenv("REDMINE_MCP_CONFIRM_HEADLESS_POLICY", "approve")
        assert await confirm_destructive(None, "delete X") is None

    async def test_human_approval_proceeds(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_CONFIRM_DESTRUCTIVE", "true")
        ctx = MagicMock()
        ctx.elicit = AsyncMock(return_value=AcceptedElicitation(data="Approve"))
        assert await confirm_destructive(ctx, "delete X") is None

    async def test_human_cancel_choice_declines(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_CONFIRM_DESTRUCTIVE", "true")
        ctx = MagicMock()
        ctx.elicit = AsyncMock(return_value=AcceptedElicitation(data="Cancel"))
        result = await confirm_destructive(ctx, "delete X")
        assert result["code"] == "CONFIRMATION_DECLINED"

    async def test_declined_elicitation_declines(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_CONFIRM_DESTRUCTIVE", "true")
        ctx = MagicMock()
        ctx.elicit = AsyncMock(return_value=DeclinedElicitation())
        result = await confirm_destructive(ctx, "delete X")
        assert result["code"] == "CONFIRMATION_DECLINED"

    async def test_cancelled_elicitation_declines(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_CONFIRM_DESTRUCTIVE", "true")
        ctx = MagicMock()
        ctx.elicit = AsyncMock(return_value=CancelledElicitation())
        result = await confirm_destructive(ctx, "delete X")
        assert result["code"] == "CONFIRMATION_DECLINED"

    async def test_unsupported_client_falls_back_to_policy(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_CONFIRM_DESTRUCTIVE", "true")
        ctx = MagicMock()
        ctx.elicit = AsyncMock(side_effect=RuntimeError("client lacks elicitation"))
        result = await confirm_destructive(ctx, "delete X")
        assert result["code"] == "CONFIRMATION_UNAVAILABLE"

        monkeypatch.setenv("REDMINE_MCP_CONFIRM_HEADLESS_POLICY", "approve")
        assert await confirm_destructive(ctx, "delete X") is None
