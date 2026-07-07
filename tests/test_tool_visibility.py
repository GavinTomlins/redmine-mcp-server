"""Tests for tag-based tool visibility (FastMCP enable/disable filters).

Tools are always registered; ``server.apply_tool_visibility()`` hides
plugin tools (checklists, contacts, documents, products), admin tools,
and -- in read-only mode -- pure-write tools from ``tools/list``.
Mixed read/write ``manage_*`` tools stay visible in read-only mode
because their read actions remain usable; their write actions are
rejected at call time by ``@action_dispatch``.
"""

import pytest
from fastmcp import Client

from redmine_mcp_server import server as _server
from redmine_mcp_server import tools  # noqa: F401  -- registers tools
from redmine_mcp_server.server import apply_tool_visibility

PLUGIN_TOOLS = {
    "REDMINE_CHECKLISTS_ENABLED": {
        "get_checklist",
        "create_checklist_item",
        "update_checklist_item",
    },
    "REDMINE_CRM_ENABLED": {"manage_contact"},
    "REDMINE_DMSF_ENABLED": {"manage_document"},
    "REDMINE_PRODUCTS_ENABLED": {"manage_product"},
}

# Pure-write tools that must disappear in read-only mode.
WRITE_TOOLS = {
    "create_redmine_issue",
    "update_redmine_issue",
    "delete_redmine_issue",
    "copy_issue",
    "manage_issue_watcher",
    "manage_issue_note",
    "manage_redmine_version",
    "manage_project_member",
    "manage_time_entry",
    "import_time_entries",
    "upload_file",
    "delete_file",
}

# Mixed tools that must stay visible in read-only mode (read actions
# remain usable; write actions are guarded at call time).
MIXED_TOOLS = {
    "manage_issue_relation",
    "manage_issue_category",
    "manage_redmine_wiki_page",
}


async def _listed_names():
    async with Client(_server.mcp) as client:
        return {t.name for t in await client.list_tools()}


@pytest.fixture
def reset_visibility(monkeypatch):
    """Re-apply visibility after the test restores the environment."""
    yield monkeypatch
    monkeypatch.undo()
    apply_tool_visibility()


@pytest.mark.asyncio
async def test_plugin_tools_hidden_by_default(reset_visibility):
    for var in PLUGIN_TOOLS:
        reset_visibility.delenv(var, raising=False)
    apply_tool_visibility()
    names = await _listed_names()
    for var, tools_ in PLUGIN_TOOLS.items():
        assert not (tools_ & names), f"{var} tools listed while flag unset"


@pytest.mark.asyncio
@pytest.mark.parametrize("var,expected", sorted(PLUGIN_TOOLS.items()))
async def test_plugin_tools_visible_when_enabled(reset_visibility, var, expected):
    reset_visibility.setenv(var, "true")
    apply_tool_visibility()
    names = await _listed_names()
    assert expected <= names, f"{var}=true should expose {expected}"


@pytest.mark.asyncio
async def test_read_only_mode_hides_pure_write_tools(reset_visibility):
    reset_visibility.setenv("REDMINE_MCP_READ_ONLY", "true")
    apply_tool_visibility()
    names = await _listed_names()
    listed_writes = WRITE_TOOLS & names
    assert not listed_writes, f"write tools listed in read-only mode: {listed_writes}"
    assert MIXED_TOOLS <= names, "mixed tools must stay visible in read-only mode"


@pytest.mark.asyncio
async def test_read_only_off_lists_write_tools(reset_visibility):
    reset_visibility.setenv("REDMINE_MCP_READ_ONLY", "false")
    apply_tool_visibility()
    names = await _listed_names()
    assert WRITE_TOOLS <= names


@pytest.mark.asyncio
async def test_apply_tool_visibility_is_idempotent(reset_visibility):
    """Repeated application replaces prior filters instead of stacking."""
    before = len(_server.mcp._transforms)
    apply_tool_visibility()
    apply_tool_visibility()
    apply_tool_visibility()
    assert len(_server.mcp._transforms) == before


@pytest.mark.asyncio
async def test_every_tool_has_annotations_and_capability_tag(reset_visibility):
    """Registration hygiene: each tool declares annotations and exactly one
    capability tag (read / write / mixed)."""
    for var in PLUGIN_TOOLS:
        reset_visibility.setenv(var, "true")
    reset_visibility.setenv("REDMINE_MCP_EXPOSE_ADMIN_TOOLS", "true")
    apply_tool_visibility()

    async with Client(_server.mcp) as client:
        listed = await client.list_tools()
    assert len(listed) >= 45

    tools_by_name = await _server.mcp.list_tools()
    for tool in tools_by_name:
        assert tool.annotations is not None, f"{tool.name} missing annotations"
        assert tool.annotations.title, f"{tool.name} missing annotation title"
        assert tool.annotations.readOnlyHint is not None, (
            f"{tool.name} missing readOnlyHint"
        )
        capability = {"read", "write", "mixed"} & (tool.tags or set())
        assert len(capability) == 1, (
            f"{tool.name} must have exactly one capability tag, got {tool.tags}"
        )
        if "read" in capability:
            assert tool.annotations.readOnlyHint is True
        else:
            assert tool.annotations.readOnlyHint is False
