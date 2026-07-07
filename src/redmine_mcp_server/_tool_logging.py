"""FastMCP middleware logging every tool call (name, latency, outcome).

One INFO line per tool call gives operators an audit trail and latency
signal without enabling debug logging. Correlation: if no HTTP request
id is bound (e.g. stdio transport), a per-call id is generated so
related log lines still group.
"""

import logging
import time
import uuid

from fastmcp.server.middleware import Middleware
from fastmcp.tools.tool import ToolResult

from ._logging import request_id_var, tool_name_var

logger = logging.getLogger("redmine_mcp_server.tools")


class ToolLoggingMiddleware(Middleware):
    async def on_call_tool(self, context, call_next):
        tool_name = getattr(context.message, "name", "?")
        tool_token = tool_name_var.set(tool_name)
        request_token = None
        if request_id_var.get() == "-":
            request_token = request_id_var.set(f"tool-{uuid.uuid4().hex[:12]}")

        start = time.perf_counter()
        try:
            result = await call_next(context)
        except Exception as exc:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.warning(
                "tool=%s status=exception error=%s duration_ms=%.1f",
                tool_name,
                type(exc).__name__,
                duration_ms,
            )
            raise
        else:
            duration_ms = (time.perf_counter() - start) * 1000
            is_error = isinstance(result, ToolResult) and result.is_error
            logger.info(
                "tool=%s status=%s duration_ms=%.1f",
                tool_name,
                "error" if is_error else "ok",
                duration_ms,
            )
            return result
        finally:
            tool_name_var.reset(tool_token)
            if request_token is not None:
                request_id_var.reset(request_token)
