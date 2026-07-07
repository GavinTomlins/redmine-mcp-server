# Architecture Decision Records

Records follow the [MADR](https://adr.github.io/madr/) convention: each
file captures one decision with Status, Context, Decision, and
Consequences sections, numbered in the order the decisions were recorded.

## Index

- [0001](0001-three-auth-modes.md) — Three authentication modes: legacy API-key/basic auth (default), OAuth via RFC 7662 introspection, and FastMCP OAuthProxy over Redmine Doorkeeper.
- [0002](0002-error-envelope-with-iserror.md) — Tools return `{"error", "code", "hint"}` envelopes; middleware flips MCP `isError` and unexpected exceptions are masked.
- [0003](0003-tag-based-tool-visibility.md) — All tools always registered and tagged; env-driven tag filters hide them, with call-time guards as backstop.
- [0004](0004-transports.md) — Stateless streamable HTTP as the primary transport (plus custom routes); native stdio for local clients in legacy auth mode only.
- [0005](0005-pydantic-settings-fresh-reads.md) — pydantic-settings `Settings` as the typed config surface, constructed fresh per call with lenient flag/numeric parsing.
- [0006](0006-resilience.md) — Method-aware Redmine retries and a TTL metadata cache restricted to legacy auth mode.
