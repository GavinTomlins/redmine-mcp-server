"""FastMCP server instance.

The single source of truth for the `mcp` object that all `@mcp.tool()`
decorators register against. Tool modules import `mcp` from here.

Importing this module does NOT register any tools -- only `tools/__init__.py`
(via `from . import tools` in `main.py`) triggers tool registration.

In OAuth mode (``REDMINE_AUTH_MODE=oauth``), the FastMCP instance is
constructed with a ``RemoteAuthProvider`` that validates Bearer tokens
against Doorkeeper's RFC 7662 introspection endpoint. In OAuth proxy mode
(``REDMINE_AUTH_MODE=oauth-proxy``), FastMCP's ``OAuthProxy`` handles client
registration and the authorization code flow, then validates upstream Redmine
tokens with the same introspection endpoint. In legacy mode the instance is
built without ``auth=`` and behaves as before.
"""

import os
from importlib.metadata import PackageNotFoundError, version

from fastmcp import FastMCP

from ._tool_error_middleware import (
    CleanValidationErrorMiddleware,
    ErrorEnvelopeSignalingMiddleware,
)
from ._tool_logging import ToolLoggingMiddleware

REDMINE_AUTH_MODE = os.environ.get("REDMINE_AUTH_MODE", "legacy").lower()

INSTRUCTIONS = """\
Tools for reading and managing a Redmine project-management instance:
issues, projects, wiki pages, time tracking, file attachments, and
full-text search.

Usage notes:
- Discover context before writing: list_redmine_projects,
  list_redmine_trackers, list_redmine_issue_statuses and
  list_redmine_issue_priorities return the valid ids that create/update
  tools expect.
- List tools are paginated via limit/offset and include a pagination
  block in the response; page through rather than raising limits.
- On failure, tools return a dict with an "error" key and usually a
  "hint" explaining how to correct the call.
- Tools that require optional Redmine plugins (checklists, contacts/CRM,
  documents/DMSF, products) or operator opt-in (admin) are hidden unless
  the corresponding feature flag is enabled on the server.
"""


def _package_version() -> str:
    """Version reported in the MCP initialize response."""
    try:
        return version("redmine-mcp-server")
    except PackageNotFoundError:
        return "dev"


def _select_auth_provider(auth_mode: str):
    """Return the FastMCP auth provider for the given mode, or None.

    Extracted so tests can exercise the selection without reloading this
    module (a reload mutates the global ``mcp`` instance and disrupts
    tool registration in other test modules).
    """
    if auth_mode == "oauth":
        from ._auth import build_remote_auth

        return build_remote_auth()
    if auth_mode == "oauth-proxy":
        from ._oauth_proxy import build_oauth_proxy

        return build_oauth_proxy()
    return None


AUTH_PROVIDER = _select_auth_provider(REDMINE_AUTH_MODE)

mcp = FastMCP(
    "redmine_mcp_tools",
    instructions=INSTRUCTIONS,
    version=_package_version(),
    website_url="https://github.com/jztan/redmine-mcp-server",
    auth=AUTH_PROVIDER,
    # Tests (and hot-reload workflows) re-import tool modules, which
    # re-runs the @mcp.tool decorators; "replace" keeps that idempotent
    # instead of erroring on the duplicate registration.
    on_duplicate="replace",
    # Unexpected (non-envelope) exceptions are masked from clients; our
    # own error envelopes and validation messages are unaffected since
    # they are returned as results, not raised.
    mask_error_details=True,
)
# Outermost first: tool logging measures the full call (including the
# other middleware); the signaling middleware flips isError on any error
# envelope flowing back, including those produced by the validation
# middleware below it.
mcp.add_middleware(ToolLoggingMiddleware())
mcp.add_middleware(ErrorEnvelopeSignalingMiddleware())
mcp.add_middleware(CleanValidationErrorMiddleware())

# Visibility transforms appended by apply_tool_visibility(), tracked so a
# re-run (tests, env changes) replaces them instead of stacking new ones.
_VISIBILITY_TRANSFORMS: list = []


def apply_tool_visibility() -> None:
    """Hide tools whose capability is switched off by environment flags.

    Tools are always registered; this applies FastMCP tag-based visibility
    filters on top, so disabled tools disappear from ``tools/list`` instead
    of erroring at call time. Call-time guards remain as a backstop.

    Tag vocabulary (assigned in the @mcp.tool decorators):
    - ``admin``: operator tools, hidden unless REDMINE_MCP_EXPOSE_ADMIN_TOOLS
    - ``checklists`` / ``contacts`` / ``documents`` / ``products``: plugin
      tools, hidden unless the matching REDMINE_*_ENABLED flag is set
    - ``write``: pure write tools, hidden in read-only mode; tools mixing
      read and write actions are tagged ``mixed`` and stay visible (their
      write actions are rejected at call time)

    Safe to call repeatedly: previously applied filters are removed first.
    """
    from ._env import (
        _admin_tools_enabled,
        _is_checklists_enabled,
        _is_crm_enabled,
        _is_dmsf_enabled,
        _is_products_enabled,
        _is_read_only_mode,
    )

    for transform in _VISIBILITY_TRANSFORMS:
        try:
            mcp._transforms.remove(transform)
        except ValueError:
            pass
    _VISIBILITY_TRANSFORMS.clear()

    before = len(mcp._transforms)
    if not _admin_tools_enabled():
        mcp.disable(tags={"admin"})
    if not _is_checklists_enabled():
        mcp.disable(tags={"checklists"})
    if not _is_crm_enabled():
        mcp.disable(tags={"contacts"})
    if not _is_dmsf_enabled():
        mcp.disable(tags={"documents"})
    if not _is_products_enabled():
        mcp.disable(tags={"products"})
    if _is_read_only_mode():
        mcp.disable(tags={"write"})
    _VISIBILITY_TRANSFORMS.extend(mcp._transforms[before:])
