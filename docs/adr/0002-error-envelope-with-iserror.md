# 0002. Error envelopes returned as results, with middleware-driven isError

## Status

Accepted

## Context

Tool failures need to serve two audiences at once:

- **LLM agents** need structured, actionable detail — what failed, a
  stable machine-readable code, and a hint for correcting the call.
  A raised exception reaches MCP clients as an opaque error string.
- **Strict MCP clients** need spec-compliant failure signaling: the
  `isError` flag on the tool result, not a success-shaped payload that
  happens to describe a failure.

Additionally, 71+ test modules call tool functions directly (not
through the MCP protocol) and assert on returned dicts; a switch to
raising exceptions would churn the entire test suite. Finally, truly
unexpected exceptions (bugs, upstream stack traces) should not leak
internals to remote callers.

## Decision

Tool bodies report failures by **returning** an envelope dict —
`{"error": str, "code": str, "hint": str}` (see
`_errors._handle_redmine_error`) — rather than raising.

`ErrorEnvelopeSignalingMiddleware`
(`src/redmine_mcp_server/_tool_error_middleware.py`) inspects every
tool result and flips MCP `isError: true` when the structured content
is an error envelope (flat or under FastMCP's
`x-fastmcp-wrap-result` `result` key), leaving content untouched.

`CleanValidationErrorMiddleware` converts raw Pydantic
argument-validation errors into the same envelope shape, so bad
arguments produce an actionable `INVALID_ARGUMENTS` envelope instead of
a verbose Pydantic error dump.

The FastMCP instance is constructed with `mask_error_details=True`
(`server.py`), so unexpected raised exceptions are hidden from clients;
our envelopes are unaffected because they are returned, not raised.

## Consequences

- Agents keep `code`/`hint` detail; strict clients get structural
  failure signaling — both from the same result.
- Direct-call tests remain stable: they see plain dicts, no protocol
  layer required.
- A top-level non-empty `"error"` string key is reserved: success
  payloads must never use it, since the middleware treats it as
  authoritative.
- New tools must follow the return-envelope convention; a tool that
  raises instead gets a masked, detail-free error.
