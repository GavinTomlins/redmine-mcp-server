"""Logging setup: correlation ids, secret redaction, optional JSON output.

Implemented on stdlib ``logging`` (no structlog dependency) since every
call site in this codebase already logs through stdlib loggers:

- ``request_id_var`` / ``tool_name_var``: contextvars stamped onto every
  log record by :class:`RequestContextFilter`. The HTTP request id comes
  from ``RequestIdASGIMiddleware`` (``X-Request-ID`` header or a fresh
  UUID); tool calls get their id from ``ToolLoggingMiddleware`` in
  ``_tool_logging.py`` so stdio transport is correlated too.
- :class:`RedactionFilter`: applies the same secret scrubbing used for
  client-facing errors (``_errors._scrub_error_message``) to every log
  message, so API keys and Bearer tokens never reach log sinks.
- ``REDMINE_MCP_LOG_FORMAT=json`` switches to one-JSON-object-per-line
  output for log aggregators; the default remains human-readable text.
- ``REDMINE_MCP_LOG_LEVEL`` sets the root level (default INFO).
"""

import contextvars
import json
import logging
import uuid
from datetime import datetime, timezone

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)
tool_name_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "tool_name", default="-"
)


class RequestContextFilter(logging.Filter):
    """Stamp correlation contextvars onto every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        record.tool_name = tool_name_var.get()
        return True


class RedactionFilter(logging.Filter):
    """Scrub secret patterns from the rendered message.

    Never raises: a logging filter runs inside every ``logger.*`` call,
    including calls made while other modules are still importing, so any
    exception here would crash the caller (and potentially startup).
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            from ._errors import _scrub_error_message

            message = record.getMessage()
            scrubbed = _scrub_error_message(message)
            if scrubbed != message:
                record.msg = scrubbed
                record.args = ()
        except Exception:
            pass
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line; fields chosen for log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(
                record.created, tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "tool": getattr(record, "tool_name", "-"),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    """Configure root logging from REDMINE_MCP_LOG_LEVEL / _LOG_FORMAT.

    Idempotent: reconfigures the root handler in place, so calling it
    again (tests, reloads) does not stack handlers.
    """
    from .config import get_settings

    settings = get_settings()
    level = getattr(logging, settings.redmine_mcp_log_level.upper(), logging.INFO)

    handler = logging.StreamHandler()
    if settings.redmine_mcp_log_format == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)-8s [%(request_id)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
    handler.addFilter(RequestContextFilter())
    handler.addFilter(RedactionFilter())

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)


class RequestIdASGIMiddleware:
    """Pure-ASGI middleware assigning a correlation id per HTTP request.

    Uses the incoming ``X-Request-ID`` header when present (gateway /
    load-balancer supplied), otherwise a fresh UUID4. The id is bound to
    a contextvar inherited by all downstream async work and echoed back
    in the response headers.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = None
        for name, value in scope.get("headers", []):
            if name == b"x-request-id":
                incoming = value.decode("latin-1")[:128]
                break
        request_id = incoming or str(uuid.uuid4())
        token = request_id_var.set(request_id)

        async def send_with_header(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            request_id_var.reset(token)
