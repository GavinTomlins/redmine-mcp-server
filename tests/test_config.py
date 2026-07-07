"""Tests for the pydantic-settings configuration model (config.py).

``get_settings()`` returns a fresh instance per call so
``monkeypatch.setenv`` remains effective -- the same dynamic-read
semantics the historical ``_env.py`` helpers rely on.
"""

import pytest

from redmine_mcp_server.config import Settings, get_settings, parse_truthy


@pytest.mark.unit
class TestParseTruthy:
    def test_truthy_values(self):
        for value in ("1", "true", "TRUE", " yes ", "on", True):
            assert parse_truthy(value) is True

    def test_falsy_values(self):
        for value in ("0", "false", "no", "off", "", "garbage", None, False):
            assert parse_truthy(value) is False


@pytest.mark.unit
class TestSettingsDefaults:
    def test_flag_defaults_off(self, monkeypatch):
        for var in (
            "REDMINE_MCP_READ_ONLY",
            "REDMINE_CHECKLISTS_ENABLED",
            "REDMINE_CRM_ENABLED",
            "REDMINE_DMSF_ENABLED",
            "REDMINE_PRODUCTS_ENABLED",
            "REDMINE_MCP_EXPOSE_ADMIN_TOOLS",
            "AUTO_CLEANUP_ENABLED",
        ):
            monkeypatch.delenv(var, raising=False)
        s = get_settings()
        assert s.redmine_mcp_read_only is False
        assert s.redmine_checklists_enabled is False
        assert s.auto_cleanup_enabled is False

    def test_server_defaults(self, monkeypatch):
        for var in ("SERVER_HOST", "SERVER_PORT", "REDMINE_MCP_TRANSPORT"):
            monkeypatch.delenv(var, raising=False)
        s = get_settings()
        assert s.server_host == "127.0.0.1"
        assert s.server_port == 8000
        assert s.redmine_mcp_transport == "http"

    def test_attachment_defaults(self, monkeypatch):
        for var in (
            "ATTACHMENTS_DIR",
            "CLEANUP_INTERVAL_MINUTES",
            "ATTACHMENT_EXPIRES_MINUTES",
        ):
            monkeypatch.delenv(var, raising=False)
        s = get_settings()
        assert s.attachments_dir == "./attachments"
        assert s.cleanup_interval_minutes == 10.0
        assert s.attachment_expires_minutes == 60.0


@pytest.mark.unit
class TestSettingsParsing:
    def test_flags_accept_truthy_set(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_READ_ONLY", "YES")
        assert get_settings().redmine_mcp_read_only is True

    def test_flags_treat_garbage_as_false(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_READ_ONLY", "garbage")
        assert get_settings().redmine_mcp_read_only is False

    def test_lenient_numeric_falls_back_to_default(self, monkeypatch):
        monkeypatch.setenv("CLEANUP_INTERVAL_MINUTES", "not-a-number")
        assert get_settings().cleanup_interval_minutes == 10.0

    def test_lenient_numeric_parses_valid_input(self, monkeypatch):
        monkeypatch.setenv("HEALTH_INTROSPECTION_TTL_SECONDS", "120")
        assert get_settings().health_introspection_ttl_seconds == 120

    def test_transport_is_normalized(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_TRANSPORT", " STDIO ")
        assert get_settings().redmine_mcp_transport == "stdio"

    def test_invalid_transport_raises(self, monkeypatch):
        from pydantic import ValidationError

        monkeypatch.setenv("REDMINE_MCP_TRANSPORT", "carrier-pigeon")
        with pytest.raises(ValidationError):
            Settings()

    def test_fresh_read_per_call(self, monkeypatch):
        monkeypatch.setenv("REDMINE_MCP_READ_ONLY", "false")
        assert get_settings().redmine_mcp_read_only is False
        monkeypatch.setenv("REDMINE_MCP_READ_ONLY", "true")
        assert get_settings().redmine_mcp_read_only is True


@pytest.mark.unit
class TestEnvHelperDelegation:
    """The historical _env.py helpers must stay monkeypatch-compatible."""

    def test_read_only_helper(self, monkeypatch):
        from redmine_mcp_server._env import _is_read_only_mode

        monkeypatch.setenv("REDMINE_MCP_READ_ONLY", "true")
        assert _is_read_only_mode() is True
        monkeypatch.setenv("REDMINE_MCP_READ_ONLY", "off")
        assert _is_read_only_mode() is False

    def test_admin_helper_garbage_is_false(self, monkeypatch):
        from redmine_mcp_server._env import _admin_tools_enabled

        monkeypatch.setenv("REDMINE_MCP_EXPOSE_ADMIN_TOOLS", "garbage")
        assert _admin_tools_enabled() is False
