"""Opt-in human-in-the-loop confirmation for destructive tools.

When ``REDMINE_MCP_CONFIRM_DESTRUCTIVE=true``, destructive tools (hard
deletes) ask the connected human for approval through MCP elicitation
before acting. Clients without elicitation support -- and direct calls
without a request context -- fall back to the headless policy:

- ``REDMINE_MCP_CONFIRM_HEADLESS_POLICY=reject`` (default): the action
  is refused with an explanatory error envelope. Explicitly enabling
  confirmation means unattended deletion should not silently proceed.
- ``REDMINE_MCP_CONFIRM_HEADLESS_POLICY=approve``: the action proceeds,
  for operators who want confirmation only where a human is present.

Default off: behavior is unchanged unless the operator opts in.
"""

import logging
from typing import Any, Dict, Optional

from fastmcp.server.elicitation import AcceptedElicitation

from .config import get_settings

logger = logging.getLogger("redmine_mcp_server")


def _headless_outcome(policy: str, description: str) -> Optional[Dict[str, Any]]:
    if policy == "approve":
        logger.info("confirm-destructive: headless auto-approve for %s", description)
        return None
    return {
        "error": (
            f"Destructive action requires confirmation but this client "
            f"does not support elicitation: {description}"
        ),
        "code": "CONFIRMATION_UNAVAILABLE",
        "hint": (
            "Use an MCP client with elicitation support, or set "
            "REDMINE_MCP_CONFIRM_HEADLESS_POLICY=approve / disable "
            "REDMINE_MCP_CONFIRM_DESTRUCTIVE on the server."
        ),
    }


async def confirm_destructive(ctx, description: str) -> Optional[Dict[str, Any]]:
    """Ask the human to approve a destructive action.

    Returns ``None`` when the action may proceed, or an error envelope
    dict to return to the caller when it may not.
    """
    settings = get_settings()
    if not settings.redmine_mcp_confirm_destructive:
        return None

    policy = settings.redmine_mcp_confirm_headless_policy
    if ctx is None:
        return _headless_outcome(policy, description)

    try:
        result = await ctx.elicit(
            f"Approve this irreversible action? {description}",
            response_type=["Approve", "Cancel"],
        )
    except Exception as exc:
        logger.info(
            "confirm-destructive: elicitation unavailable (%s); headless policy=%s",
            type(exc).__name__,
            policy,
        )
        return _headless_outcome(policy, description)

    if isinstance(result, AcceptedElicitation) and result.data == "Approve":
        return None
    return {
        "error": f"Action declined by user: {description}",
        "code": "CONFIRMATION_DECLINED",
        "hint": "The human reviewer did not approve this destructive action.",
    }
