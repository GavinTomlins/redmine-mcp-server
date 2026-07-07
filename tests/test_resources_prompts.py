"""Tests for MCP resources and prompts registration."""

import pytest
from fastmcp import Client

from redmine_mcp_server import prompts  # noqa: F401  -- registers prompts
from redmine_mcp_server import resources  # noqa: F401  -- registers resources
from redmine_mcp_server import server as _server

EXPECTED_RESOURCES = {
    "redmine://server-info",
    "redmine://enumerations/statuses",
    "redmine://enumerations/trackers",
    "redmine://enumerations/priorities",
}

EXPECTED_PROMPTS = {"triage_project", "daily_standup", "report_bug"}


@pytest.mark.asyncio
async def test_resources_are_registered():
    async with Client(_server.mcp) as client:
        uris = {str(r.uri) for r in await client.list_resources()}
    assert EXPECTED_RESOURCES <= uris


@pytest.mark.asyncio
async def test_prompts_are_registered():
    async with Client(_server.mcp) as client:
        names = {p.name for p in await client.list_prompts()}
    assert EXPECTED_PROMPTS <= names


@pytest.mark.asyncio
async def test_prompt_renders_with_arguments():
    async with Client(_server.mcp) as client:
        result = await client.get_prompt("triage_project", {"project_id": "demo"})
    text = result.messages[0].content.text
    assert "demo" in text
    assert "list_redmine_issues" in text


@pytest.mark.asyncio
async def test_server_info_resource_reads():
    async with Client(_server.mcp) as client:
        contents = await client.read_resource("redmine://server-info")
    assert contents, "resource read returned no content"
