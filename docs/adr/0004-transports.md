# 0004. Stateless streamable HTTP as primary transport, stdio for local clients

## Status

Accepted

## Context

MCP supports several transports. This server must work both as a
network service (shared, possibly load-balanced, fronted by OAuth) and
as a local process launched by clients like Claude Desktop/Code. It
also needs non-MCP HTTP endpoints: `/health` for orchestrators,
`/files/{file_id}` for serving downloaded attachments, and (in OAuth
modes) the `.well-known` metadata routes.

## Decision

The primary transport is **streamable HTTP in stateless mode**
(`src/redmine_mcp_server/main.py`):

- `build_app()` constructs the ASGI app with
  `mcp.http_app(stateless_http=True)`. Stateless operation means no
  server-side session affinity, so instances can be scaled out behind
  a plain load balancer.
- In authenticated modes, `build_authenticated_app()` wraps the MCP app
  in a Starlette application that adds the auth provider's
  `.well-known` routes plus custom routes: `/health`,
  `/files/{file_id}` (attachment serving), and `/cleanup/status`. The
  MCP app is mounted under a configurable prefix (`_mount.py`).
- Every request gets a correlation id via `RequestIdASGIMiddleware`.
- The module exports `app` at import time so tests and external ASGI
  servers can use it directly.

**Native stdio** is retained for local clients (`--transport stdio` or
`REDMINE_MCP_TRANSPORT=stdio`), but only in legacy auth mode: `main()`
exits with an error for OAuth modes, because the OAuth endpoints
require an HTTP surface. In stdio mode stdout is the protocol channel
(logging goes to stderr) and the HTTP-only custom routes are
unavailable.

## Consequences

- Hosted deployments scale horizontally with no sticky sessions, and
  orchestrators get a real `/health` endpoint.
- Local users keep the zero-network stdio setup with the same tool
  code paths.
- Attachment downloads rely on the HTTP `/files` route, so stdio-mode
  clients cannot fetch served files over HTTP from the same process.
- The transport/auth-mode matrix is deliberately incomplete (no
  stdio + OAuth) and enforced at startup rather than failing obscurely
  at request time.
