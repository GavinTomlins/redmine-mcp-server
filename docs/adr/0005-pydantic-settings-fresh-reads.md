# 0005. pydantic-settings config surface with fresh reads per call

## Status

Accepted

## Context

Configuration grew organically as ad-hoc `os.getenv` reads scattered
through `_env.py` and individual modules, each with its own parsing
quirks. A typed, documented surface was needed — but two historical
behaviors had to survive:

- **Dynamic reads**: the codebase and its tests treat most knobs as
  call-time reads (`monkeypatch.setenv` and re-check). A cached
  singleton would freeze values at first access and break that
  contract.
- **Lenient parsing**: a typo'd tuning knob has never taken the server
  down, and flags accept `1/true/yes/on` with everything else meaning
  false.

## Decision

`config.Settings` (`src/redmine_mcp_server/config.py`), built on
pydantic-settings, is the typed view of the server's environment.
Field names map 1:1 to upper-cased env vars. `get_settings()`
constructs a **fresh instance per call** on purpose; construction is
cheap (~microseconds), and hot-path callers hold one instance for the
duration of an operation rather than re-reading per field.

Parsing rules mirror the historical `_env.py` helpers:

- Feature flags use lenient truthy parsing (`parse_truthy`): garbage is
  false, never an exception.
- Numeric tuning knobs fall back to their field defaults on unparsable
  input (wrap-mode validator), matching `_get_int_env`.
- `server_host`/`server_port` and the transport are strict: a bad bind
  address should fail fast at startup, not silently bind elsewhere.

Deliberately **excluded** from `Settings` (documented in the module
docstring): `_client.py`'s module-level `REDMINE_*` attributes, which
are a test-compatibility contract (tests patch them directly); OAuth
secrets, which support the `{VAR}_FILE` convention via
`_env.get_secret`; and URL/path composition helpers with their own
normalization.

## Consequences

- One documented, typed place to discover configuration, with
  validation behavior stated per field group.
- `monkeypatch.setenv`-style tests keep working unchanged.
- Per-call construction means no cross-request staleness, at a small
  (negligible) allocation cost; callers must not cache instances across
  operations if they want fresh values.
- The exclusion list is intentional debt: migrating `_client.py` would
  require changing the test-patching contract first.
