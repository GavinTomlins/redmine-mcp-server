"""Validated environment configuration (pydantic-settings).

``Settings`` is the documented, typed view of the server's environment
variables. ``get_settings()`` constructs a **fresh instance per call** on
purpose: the codebase (and its tests) treat most knobs as dynamic
call-time reads (``monkeypatch.setenv`` + re-check), so a cached
singleton would change behavior. Construction is cheap (~microseconds);
callers on hot paths should hold the instance for the duration of one
operation rather than re-reading per field.

Parsing rules match the historical helpers in ``_env.py``:

- Feature flags accept ``1/true/yes/on`` (case-insensitive) as true and
  treat anything else -- including garbage -- as false, never raising.
- Numeric tuning knobs fall back to their defaults on unparsable input
  instead of raising, matching ``_get_int_env``.
- ``server_host``/``server_port`` and the transport are strict: a bad
  value should fail fast at startup, not silently bind elsewhere.

Not yet routed through ``Settings`` (kept as direct env readers on
purpose; candidates for later phases):

- ``_client.py``: module-level ``REDMINE_*`` attributes are a
  test-compatibility contract (tests patch them directly).
- ``_auth.py`` / ``_oauth_proxy.py`` / ``_env.get_secret``: OAuth
  secrets support the ``{VAR}_FILE`` Docker/K8s convention, which
  ``get_secret`` implements.
- ``_http_routes.py`` / ``_mount.py`` / ``_serialization.py`` /
  ``tools/files.py``: URL/path composition helpers with their own
  normalization.
"""

from typing import Literal, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_TRUTHY = {"1", "true", "yes", "on"}


def parse_truthy(value: object) -> bool:
    """Lenient boolean parsing: ``1/true/yes/on`` -> True, all else False."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in _TRUTHY


class Settings(BaseSettings):
    """Typed view of the server's environment configuration.

    Field names map 1:1 to their upper-cased environment variables
    (e.g. ``redmine_mcp_read_only`` <- ``REDMINE_MCP_READ_ONLY``).
    """

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    # --- Feature flags (lenient truthy parsing) ---------------------------
    redmine_mcp_read_only: bool = False
    redmine_agile_enabled: bool = False
    redmine_checklists_enabled: bool = False
    redmine_products_enabled: bool = False
    redmine_crm_enabled: bool = False
    redmine_dmsf_enabled: bool = False
    redmine_mcp_expose_admin_tools: bool = False
    redmine_allow_private_fetch_urls: bool = False
    redmine_autofill_required_custom_fields: bool = False
    redmine_per_user_audit_identity: bool = False
    redmine_per_user_trust_proxy: bool = False
    auto_cleanup_enabled: bool = False

    # --- Server binding / transport (strict) ------------------------------
    server_host: str = "127.0.0.1"
    server_port: int = 8000
    redmine_mcp_transport: Literal["http", "stdio"] = "http"

    # --- Attachment handling (lenient numerics) ---------------------------
    attachments_dir: str = "./attachments"
    cleanup_interval_minutes: float = 10.0
    attachment_expires_minutes: float = 60.0

    # --- Redmine API resilience (lenient numerics) -------------------------
    redmine_retry_max_attempts: int = 3
    redmine_retry_backoff_seconds: float = 0.5
    redmine_metadata_cache_ttl_seconds: float = 300.0

    # --- OAuth health probe ------------------------------------------------
    health_introspection_ttl_seconds: int = 30

    # --- Optional public endpoint overrides (HTTP file serving) -----------
    public_host: Optional[str] = None
    public_port: Optional[str] = None

    # --- Logging ------------------------------------------------------------
    redmine_mcp_log_level: str = "INFO"
    redmine_mcp_log_format: Literal["text", "json"] = "text"

    # --- Human-in-the-loop confirmation ------------------------------------
    redmine_mcp_confirm_destructive: bool = False
    redmine_mcp_confirm_headless_policy: Literal["approve", "reject"] = "reject"

    @field_validator(
        "redmine_mcp_read_only",
        "redmine_agile_enabled",
        "redmine_checklists_enabled",
        "redmine_products_enabled",
        "redmine_crm_enabled",
        "redmine_dmsf_enabled",
        "redmine_mcp_expose_admin_tools",
        "redmine_allow_private_fetch_urls",
        "redmine_autofill_required_custom_fields",
        "redmine_per_user_audit_identity",
        "redmine_per_user_trust_proxy",
        "auto_cleanup_enabled",
        "redmine_mcp_confirm_destructive",
        mode="before",
    )
    @classmethod
    def _lenient_bool(cls, value: object) -> bool:
        return parse_truthy(value)

    @field_validator(
        "cleanup_interval_minutes",
        "attachment_expires_minutes",
        "health_introspection_ttl_seconds",
        "redmine_retry_max_attempts",
        "redmine_retry_backoff_seconds",
        "redmine_metadata_cache_ttl_seconds",
        mode="wrap",
    )
    @classmethod
    def _lenient_numeric(cls, value, handler, info):
        """Fall back to the field default on unparsable input.

        Matches the historical ``_get_int_env`` behavior: a typo'd tuning
        knob should not take the server down.
        """
        try:
            return handler(value)
        except ValueError:
            return cls.model_fields[info.field_name].default

    @field_validator(
        "redmine_mcp_transport",
        "redmine_mcp_log_format",
        "redmine_mcp_confirm_headless_policy",
        mode="before",
    )
    @classmethod
    def _normalize_lowercase(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


def get_settings() -> Settings:
    """Return a freshly constructed :class:`Settings` (see module docstring)."""
    return Settings()
