"""MCP resources: stable read-only data exposed alongside the tools.

Resources let clients read instance-global context (enumerations, server
metadata) without spending a tool call. They reuse the same fetchers as
the corresponding tools, including the metadata TTL cache.
"""

from typing import Any, Dict, List, Union

from .server import mcp
from .tools.enumeration import (
    list_redmine_issue_priorities,
    list_redmine_issue_statuses,
    list_redmine_trackers,
)
from .tools.meta import get_mcp_server_info


@mcp.resource(
    "redmine://server-info",
    name="Server Info",
    description="Redmine MCP server version, auth mode, and enabled plugins.",
    mime_type="application/json",
    tags={"meta", "read"},
)
async def server_info_resource() -> Dict[str, Any]:
    return await get_mcp_server_info()


@mcp.resource(
    "redmine://enumerations/statuses",
    name="Issue Statuses",
    description="All issue statuses (valid status_id values) in this Redmine.",
    mime_type="application/json",
    tags={"enumeration", "read"},
)
async def statuses_resource() -> Union[List[Dict[str, Any]], Dict[str, Any]]:
    return await list_redmine_issue_statuses()


@mcp.resource(
    "redmine://enumerations/trackers",
    name="Trackers",
    description="All trackers (valid tracker_id values) in this Redmine.",
    mime_type="application/json",
    tags={"enumeration", "read"},
)
async def trackers_resource() -> Union[List[Dict[str, Any]], Dict[str, Any]]:
    return await list_redmine_trackers()


@mcp.resource(
    "redmine://enumerations/priorities",
    name="Issue Priorities",
    description="All issue priorities (valid priority_id values) in this Redmine.",
    mime_type="application/json",
    tags={"enumeration", "read"},
)
async def priorities_resource() -> Union[List[Dict[str, Any]], Dict[str, Any]]:
    return await list_redmine_issue_priorities()
