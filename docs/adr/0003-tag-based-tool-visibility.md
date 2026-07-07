# 0003. Tag-based tool visibility with call-time guards as backstop

## Status

Accepted

## Context

The server exposes a large tool surface, but not every deployment wants
all of it: plugin tools (checklists, contacts/CRM, documents/DMSF,
products) are useless without the matching Redmine plugin, admin tools
need operator opt-in, and read-only deployments must not offer write
tools. Options considered:

- **Conditional registration** — only register enabled tools. This
  scatters `if` logic across registration, complicates tests (the tool
  set depends on import-time environment), and cannot be re-evaluated
  without re-importing modules.
- **Call-time rejection only** — register everything, reject disabled
  calls. Simple, but disabled tools still pollute `tools/list`, wasting
  agent context and inviting doomed calls.

## Decision

All tools are **always registered**, each tagged in its `@mcp.tool`
decorator with a domain tag (e.g. `checklists`, `contacts`,
`documents`, `products`, `admin`) and an access tag (`read`, `write`,
or `mixed` for tools combining read and write actions).

`server.apply_tool_visibility()` (`src/redmine_mcp_server/server.py`)
translates environment flags into FastMCP tag-based filters via
`mcp.disable(tags={...})`: plugin tags are hidden unless the matching
`REDMINE_*_ENABLED` flag is set, `admin` requires
`REDMINE_MCP_EXPOSE_ADMIN_TOOLS`, and read-only mode
(`REDMINE_MCP_READ_ONLY`) hides `write` tools. `mixed` tools stay
visible in read-only mode; their write actions are rejected at call
time. Applied transforms are tracked in `_VISIBILITY_TRANSFORMS` so
re-running the function replaces filters instead of stacking them.

Call-time guards in the tool bodies remain as a backstop for anything
that slips past visibility filtering.

## Consequences

- Disabled tools disappear from `tools/list` instead of erroring at
  call time, keeping agent context lean.
- Registration is unconditional and import-order-independent, which
  keeps tests simple and `on_duplicate="replace"` idempotent.
- Visibility can be recomputed at runtime (tests, env changes) by
  calling `apply_tool_visibility()` again.
- Security does not rest on visibility alone: the call-time guards are
  the enforcement layer, tags are the UX layer.
- The tag vocabulary is a contract: new tools must be tagged correctly
  or they escape the filters.
