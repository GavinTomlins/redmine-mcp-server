"""Idempotent .env discovery and loading for startup.

Search order mirrors ``_client.py``'s import-time loading (cwd first,
then the package/repo directory, then python-dotenv's default
discovery). ``main.py`` calls this BEFORE configuring logging --
otherwise .env-provided settings like ``REDMINE_MCP_LOG_FORMAT`` would
be read too late to take effect. ``_client.py`` keeps its own loading
block (its ``_env_loaded`` / ``_env_paths`` attributes are pinned by
tests); running both is harmless since python-dotenv never overrides
already-set variables.
"""

import logging
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger("redmine_mcp_server")

_loaded = False


def load_env_files() -> None:
    """Load the first .env found (cwd, then package dir); idempotent."""
    global _loaded
    if _loaded:
        return
    _loaded = True

    env_paths = [
        Path.cwd() / ".env",  # User's current working directory (priority)
        Path(__file__).parent.parent.parent / ".env",  # Package dir fallback
    ]
    for env_path in env_paths:
        if env_path.exists():
            load_dotenv(dotenv_path=str(env_path))
            logger.info(f"Loaded .env from: {env_path}")
            return

    # Default load_dotenv() discovery as final fallback.
    load_dotenv()
