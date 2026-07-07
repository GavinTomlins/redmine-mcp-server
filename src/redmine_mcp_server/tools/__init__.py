"""MCP tool implementations, grouped by Redmine resource.

Importing this package triggers ``@mcp.tool()`` registration for all tools.
"""

from ..server import apply_tool_visibility
from . import (
    checklists,  # noqa: F401  -- triggers @mcp.tool() registration
    contacts,  # noqa: F401  -- triggers @mcp.tool() registration
    documents,  # noqa: F401  -- triggers @mcp.tool() registration
    enumeration,  # noqa: F401  -- triggers @mcp.tool() registration
    files,  # noqa: F401  -- triggers @mcp.tool() registration
    gantt,  # noqa: F401  -- triggers @mcp.tool() registration
    issues,  # noqa: F401  -- triggers @mcp.tool() registration
    meta,  # noqa: F401  -- triggers @mcp.tool() registration
    products,  # noqa: F401  -- triggers @mcp.tool() registration
    projects,  # noqa: F401  -- triggers @mcp.tool() registration
    search,  # noqa: F401  -- triggers @mcp.tool() registration
    time_tracking,  # noqa: F401  -- triggers @mcp.tool() registration
    wiki,  # noqa: F401  -- triggers @mcp.tool() registration
)

# Hide admin/plugin/write tools that the environment has switched off.
# Visibility filters are dynamic (evaluated at tools/list and call time),
# so tools registered after this point (e.g. the apps package) are still
# covered.
apply_tool_visibility()
