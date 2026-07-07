"""
Tests for main.py module.

Tests cover:
- get_version() function
- App initialization
"""

from unittest.mock import patch

import pytest


@pytest.mark.unit
class TestGetVersion:
    """Tests for get_version function."""

    def test_get_version_installed(self):
        """Test get_version returns version when package is installed."""
        from redmine_mcp_server.main import get_version

        with patch("redmine_mcp_server.main.version", return_value="1.2.3"):
            result = get_version()

        assert result == "1.2.3"

    def test_get_version_not_installed(self):
        """Test get_version returns 'dev' when package not installed."""
        from importlib.metadata import PackageNotFoundError

        from redmine_mcp_server.main import get_version

        with patch(
            "redmine_mcp_server.main.version", side_effect=PackageNotFoundError()
        ):
            result = get_version()

        assert result == "dev"


@pytest.mark.unit
class TestAppInitialization:
    """Tests for Starlette app initialization."""

    def test_app_is_created(self):
        """Test that the Starlette app is properly created."""
        from redmine_mcp_server.main import app

        assert app is not None
        # Verify it's a Starlette app (has routes attribute)
        assert hasattr(app, "routes")

    def test_app_has_expected_routes(self):
        """Test that app has the expected routes."""
        from redmine_mcp_server.main import app

        route_paths = [route.path for route in app.routes if hasattr(route, "path")]

        # Check for custom routes (the actual paths depend on FastMCP)
        assert len(route_paths) > 0


@pytest.mark.unit
class TestMainFunction:
    """Tests for main() entry point (limited coverage possible)."""

    def test_main_imports_correctly(self):
        """Test that main module imports without errors."""
        # Just importing should not raise
        from redmine_mcp_server import main

        assert hasattr(main, "main")
        assert hasattr(main, "get_version")
        assert hasattr(main, "app")

    def test_main_function_is_callable(self):
        """Test that main() function is callable."""
        from redmine_mcp_server.main import main

        assert callable(main)

    @patch("redmine_mcp_server.main.uvicorn")
    @patch("redmine_mcp_server.main.mcp")
    @patch("redmine_mcp_server.main.logger")
    def test_main_configures_and_runs_server(self, mock_logger, mock_mcp, mock_uvicorn):
        """Test that main() configures settings and runs the server."""
        from redmine_mcp_server.main import app, main

        # Call main with explicit argv so argparse ignores pytest's argv;
        # uvicorn.run is mocked so it won't block.
        main([])

        # Verify server was started with our app (so custom routes are served)
        mock_uvicorn.run.assert_called_once()
        call_args = mock_uvicorn.run.call_args
        assert call_args[0][0] is app
        assert isinstance(call_args[1]["host"], str)
        assert isinstance(call_args[1]["port"], int)

    @patch("redmine_mcp_server.main.uvicorn")
    @patch("redmine_mcp_server.main.mcp")
    @patch("redmine_mcp_server.main.logger")
    def test_main_stdio_transport_runs_fastmcp(
        self, mock_logger, mock_mcp, mock_uvicorn
    ):
        """--transport stdio hands off to FastMCP's stdio runner, not uvicorn."""
        from redmine_mcp_server.main import main

        main(["--transport", "stdio"])

        mock_mcp.run.assert_called_once()
        assert mock_mcp.run.call_args[1]["transport"] == "stdio"
        mock_uvicorn.run.assert_not_called()

    @patch("redmine_mcp_server.main.uvicorn")
    @patch("redmine_mcp_server.main.mcp")
    @patch("redmine_mcp_server.main.logger")
    def test_main_stdio_rejected_in_oauth_mode(
        self, mock_logger, mock_mcp, mock_uvicorn, monkeypatch
    ):
        """stdio transport must fail fast when the auth mode needs HTTP."""
        from redmine_mcp_server import main as main_module

        monkeypatch.setattr(main_module, "REDMINE_AUTH_MODE", "oauth")
        with pytest.raises(SystemExit):
            main_module.main(["--transport", "stdio"])
        mock_mcp.run.assert_not_called()
        mock_uvicorn.run.assert_not_called()

    @patch("redmine_mcp_server.main.uvicorn")
    @patch("redmine_mcp_server.main.mcp")
    @patch("redmine_mcp_server.main.logger")
    def test_main_cli_host_port_override_env(self, mock_logger, mock_mcp, mock_uvicorn):
        """--host/--port flags win over SERVER_HOST/SERVER_PORT."""
        from redmine_mcp_server.main import main

        main(["--host", "0.0.0.0", "--port", "9001"])

        call_args = mock_uvicorn.run.call_args
        assert call_args[1]["host"] == "0.0.0.0"
        assert call_args[1]["port"] == 9001


@pytest.mark.unit
class TestAuthWiring:
    """FastMCP construction with native auth in OAuth mode.

    These tests exercise the ``_select_auth_provider`` helper instead of
    reloading ``server.py``. Reloading the module would rebuild the global
    ``mcp`` singleton and break every other test that has already captured
    a reference to it (tool registrations, schema introspection, etc.).
    """

    def test_oauth_mode_returns_remote_auth_provider(self, monkeypatch):
        from fastmcp.server.auth import RemoteAuthProvider

        monkeypatch.setenv("REDMINE_URL", "https://r.example.com")
        monkeypatch.setenv("REDMINE_MCP_BASE_URL", "http://localhost:3040")
        monkeypatch.setenv("REDMINE_INTROSPECT_CLIENT_ID", "cid")
        monkeypatch.setenv("REDMINE_INTROSPECT_CLIENT_SECRET", "csec")
        from redmine_mcp_server.server import _select_auth_provider

        provider = _select_auth_provider("oauth")
        assert isinstance(provider, RemoteAuthProvider)

    def test_oauth_proxy_mode_returns_oauth_proxy(self, monkeypatch, tmp_path):
        from fastmcp import settings
        from fastmcp.server.auth.oauth_proxy import OAuthProxy

        monkeypatch.setenv("REDMINE_URL", "https://r.example.com")
        monkeypatch.setenv("REDMINE_MCP_BASE_URL", "https://mcp.example.com")
        monkeypatch.setenv("REDMINE_INTROSPECT_CLIENT_ID", "cid")
        monkeypatch.setenv("REDMINE_INTROSPECT_CLIENT_SECRET", "csec")
        monkeypatch.setenv("REDMINE_MCP_JWT_SIGNING_KEY", "stable-test-signing-key")
        monkeypatch.setattr(settings, "home", tmp_path)
        from redmine_mcp_server.server import _select_auth_provider

        provider = _select_auth_provider("oauth-proxy")
        assert isinstance(provider, OAuthProxy)

    def test_legacy_mode_returns_none(self):
        from redmine_mcp_server.server import _select_auth_provider

        assert _select_auth_provider("legacy") is None

    def test_oauth_mode_missing_creds_raises(self, monkeypatch):
        monkeypatch.setenv("REDMINE_URL", "https://r.example.com")
        monkeypatch.delenv("REDMINE_INTROSPECT_CLIENT_ID", raising=False)
        monkeypatch.delenv("REDMINE_INTROSPECT_CLIENT_SECRET", raising=False)
        from redmine_mcp_server.server import _select_auth_provider

        with pytest.raises(RuntimeError, match="REDMINE_INTROSPECT_CLIENT_ID"):
            _select_auth_provider("oauth")
