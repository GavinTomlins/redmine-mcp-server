# 0001. Three authentication modes: legacy, OAuth introspection, and OAuth proxy

## Status

Accepted

## Context

The server targets two very different deployment shapes:

- **Simple self-hosted setups** — one operator, one Redmine identity,
  often running locally over stdio (Claude Desktop/Code) or on a private
  network. These users want to set `REDMINE_URL` plus an API key and be
  done.
- **Multi-user hosted deployments** — a shared MCP endpoint where each
  caller must act as their own Redmine user, with real token validation.
  Redmine 6.1+ ships Doorkeeper, giving us an upstream OAuth 2 provider
  with an RFC 7662 introspection endpoint.

MCP clients also vary: some can perform a full OAuth authorization-code
flow with dynamic client registration; others simply present a Bearer
token they already hold.

## Decision

Support three modes, selected by `REDMINE_AUTH_MODE` at startup
(`src/redmine_mcp_server/server.py::_select_auth_provider`):

1. **`legacy` (default)** — single shared identity via `REDMINE_API_KEY`
   or `REDMINE_USERNAME`/`REDMINE_PASSWORD` (`_client.py`). The FastMCP
   instance is built without `auth=`. This is the only mode that
   supports the stdio transport.
2. **`oauth`** — `RedmineAuthProvider` (`_auth.py`), a FastMCP
   `RemoteAuthProvider` that validates opaque Bearer tokens against
   Doorkeeper's `POST /oauth/introspect`, serves RFC 9728
   protected-resource metadata and RFC 8414 authorization-server
   metadata, and proxies RFC 7009 revocation. Clients bring tokens
   issued directly by Redmine.
3. **`oauth-proxy`** — FastMCP's `OAuthProxy` (`_oauth_proxy.py`)
   wraps Redmine Doorkeeper as the upstream provider: the proxy handles
   client registration and the authorization-code flow for MCP clients,
   uses Redmine as the external consent screen, and validates upstream
   tokens with the same introspection verifier.

Both OAuth modes require HTTP; `main.py` refuses `--transport stdio`
outside legacy mode because the OAuth endpoints need an HTTP surface.

## Consequences

- Simple deployments stay simple: no OAuth machinery is imported unless
  an OAuth mode is selected, and misconfiguration fails fast at boot.
- Hosted deployments get per-user identity with spec-compliant metadata
  endpoints, at the cost of a Doorkeeper patch
  (`allow_token_introspection`, see `docs/oauth-setup.md` Step 2).
- Auth mode is fixed per process; changing modes requires a restart.
- Cross-cutting features must consider all three modes (e.g. metadata
  caching is legacy-only, see ADR 0006).
