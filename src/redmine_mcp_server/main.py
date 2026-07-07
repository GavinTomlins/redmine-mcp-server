"""
Main entry point for the MCP Redmine server.

This module uses FastMCP's native HTTP transport for MCP protocol communication.
The server runs with built-in HTTP endpoints and handles MCP requests natively.

Endpoints:
    - /mcp: Handles MCP requests via streamable HTTP transport.

Modules:
    - .tools: Per-resource MCP tool registrations (issues, projects, ...).
    - .server: Shared FastMCP instance.
"""

import argparse
import logging
import os
from importlib.metadata import PackageNotFoundError, version

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Mount, Route

# Load .env BEFORE configuring logging so .env-provided settings
# (REDMINE_MCP_LOG_LEVEL / REDMINE_MCP_LOG_FORMAT) take effect; then
# configure logging before importing modules that log during init.
from ._dotenv import load_env_files  # noqa: E402
from ._logging import RequestIdASGIMiddleware, configure_logging  # noqa: E402

load_env_files()
configure_logging()

from . import (  # noqa: E402
    _http_routes,  # noqa: F401  -- registers HTTP custom routes
    apps,  # noqa: F401  -- triggers MCP App registration
    prompts,  # noqa: F401  -- registers MCP prompts
    resources,  # noqa: F401  -- registers MCP resources
    tools,  # noqa: F401  -- triggers @mcp.tool registration
)
from ._mount import (  # noqa: E402
    mcp_mount_prefix,
    mcp_path_for_http_app,
)
from .config import get_settings  # noqa: E402
from .server import AUTH_PROVIDER, mcp  # noqa: E402

logger = logging.getLogger(__name__)

REDMINE_AUTH_MODE = os.environ.get("REDMINE_AUTH_MODE", "legacy").lower()
AUTHENTICATED_AUTH_MODES = {"oauth", "oauth-proxy"}


def get_version() -> str:
    """Get package version from metadata."""
    try:
        return version("redmine-mcp-server")
    except PackageNotFoundError:
        return "dev"


def build_authenticated_app(mcp_instance, auth_provider):
    """Build a mounted ASGI app for authenticated modes."""
    mcp_path = mcp_path_for_http_app()
    mcp_app = mcp_instance.http_app(path=mcp_path, stateless_http=True)

    routes = list(auth_provider.get_well_known_routes(mcp_path=mcp_path))
    routes.extend(
        [
            Route("/health", _http_routes.health_check, methods=["GET"]),
            Route(
                "/files/{file_id}",
                _http_routes.serve_attachment,
                methods=["GET"],
            ),
            Route(
                "/cleanup/status",
                _http_routes.cleanup_status,
                methods=["GET"],
            ),
            Mount(mcp_mount_prefix(), app=mcp_app),
        ]
    )
    return Starlette(routes=routes, lifespan=mcp_app.lifespan)


def build_app():
    """Build the ASGI app."""
    if REDMINE_AUTH_MODE == "legacy-per-user":
        from ._per_user import assert_startup_attestation

        assert_startup_attestation()

    if REDMINE_AUTH_MODE in AUTHENTICATED_AUTH_MODES and AUTH_PROVIDER is not None:
        asgi_app = build_authenticated_app(mcp, AUTH_PROVIDER)
    else:
        asgi_app = mcp.http_app(stateless_http=True)

    # Correlation ids for every HTTP request (X-Request-ID or fresh UUID);
    # add_middleware keeps the Starlette app object (and its .routes)
    # intact for tests and external inspection.
    asgi_app.add_middleware(RequestIdASGIMiddleware)
    return asgi_app


# Export the Starlette app for testing and external use
app = build_app()

# Log version at module load time so it appears regardless of how the server is started
logger.info("Redmine MCP Server v%s", get_version())
logger.info("Auth mode: %s", REDMINE_AUTH_MODE)


def main(argv=None):
    """Main entry point for the console script."""
    # Note: .env is already loaded during _client import
    # Note: version/auth mode are logged at module level
    # (works for both direct and uvicorn invocation)

    settings = get_settings()

    parser = argparse.ArgumentParser(
        prog="redmine-mcp-server",
        description="MCP server for Redmine",
    )
    parser.add_argument(
        "--transport",
        choices=["http", "stdio"],
        default=settings.redmine_mcp_transport,
        help=(
            "MCP transport: 'http' serves streamable HTTP plus custom routes "
            "(default); 'stdio' speaks MCP over stdin/stdout for local "
            "clients such as Claude Desktop/Code. Also settable via "
            "REDMINE_MCP_TRANSPORT."
        ),
    )
    parser.add_argument("--host", default=None, help="Bind address (http only)")
    parser.add_argument("--port", type=int, default=None, help="Port (http only)")
    args = parser.parse_args(argv)

    if args.transport == "stdio":
        if REDMINE_AUTH_MODE in AUTHENTICATED_AUTH_MODES:
            raise SystemExit(
                "stdio transport is only available in legacy auth mode; "
                f"REDMINE_AUTH_MODE={REDMINE_AUTH_MODE} requires HTTP for "
                "the OAuth endpoints. Unset REDMINE_AUTH_MODE or run the "
                "HTTP transport."
            )
        # stdout is the MCP protocol channel in stdio mode; logging already
        # goes to stderr via basicConfig. HTTP-only custom routes (/health,
        # /files/{id} attachment serving) are unavailable in this mode.
        mcp.run(transport="stdio", show_banner=False)
        return

    host = args.host or settings.server_host
    port = args.port if args.port is not None else settings.server_port

    # Run with our app directly so custom routes (well-known endpoints) are served
    uvicorn.run(app, host=host, port=port, log_config=None)


if __name__ == "__main__":
    main()
