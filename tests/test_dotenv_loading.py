"""Tests for the early .env loader used by main.py startup (_dotenv.py)."""

import os

import pytest

from redmine_mcp_server import _dotenv


@pytest.mark.unit
class TestLoadEnvFiles:
    def test_loads_cwd_env_file(self, tmp_path, monkeypatch):
        (tmp_path / ".env").write_text("REDMINE_MCP_TEST_SENTINEL=from-dotenv\n")
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("REDMINE_MCP_TEST_SENTINEL", raising=False)
        monkeypatch.setattr(_dotenv, "_loaded", False)

        _dotenv.load_env_files()

        assert os.environ.get("REDMINE_MCP_TEST_SENTINEL") == "from-dotenv"
        monkeypatch.delenv("REDMINE_MCP_TEST_SENTINEL", raising=False)

    def test_real_env_wins_over_dotenv(self, tmp_path, monkeypatch):
        (tmp_path / ".env").write_text("REDMINE_MCP_TEST_SENTINEL=from-dotenv\n")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("REDMINE_MCP_TEST_SENTINEL", "from-real-env")
        monkeypatch.setattr(_dotenv, "_loaded", False)

        _dotenv.load_env_files()

        assert os.environ.get("REDMINE_MCP_TEST_SENTINEL") == "from-real-env"

    def test_idempotent_within_process(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(_dotenv, "_loaded", False)
        _dotenv.load_env_files()
        # Second call must be a no-op even if a .env appears afterwards.
        (tmp_path / ".env").write_text("REDMINE_MCP_TEST_SENTINEL=late\n")
        monkeypatch.delenv("REDMINE_MCP_TEST_SENTINEL", raising=False)
        _dotenv.load_env_files()
        assert os.environ.get("REDMINE_MCP_TEST_SENTINEL") is None
