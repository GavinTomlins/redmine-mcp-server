"""MCP prompt templates for common Redmine workflows.

Prompts are reusable message templates the user can invoke from their
client. Each returns instructions that guide the agent through a
multi-tool workflow using this server's tools.
"""

from .server import mcp


@mcp.prompt(
    name="triage_project",
    description="Review and triage the open issues of a project.",
    tags={"issues", "read"},
)
def triage_project(project_id: str) -> str:
    return f"""\
Triage the open issues of Redmine project '{project_id}'.

1. Call list_redmine_issues with project_id='{project_id}' and
   status_id='open' to get the backlog (page through if has_next).
2. Call list_redmine_issue_priorities and list_redmine_issue_statuses to
   learn this instance's priority and status ids.
3. For each issue, assess: Is it missing a priority or assignee? Is it
   stale (no update in 30+ days)? Is the subject/description clear?
4. Present a triage table: issue id, subject, current status/priority,
   your recommended action (close / reprioritize / assign / clarify).
5. Do NOT change anything yet -- propose the changes and wait for my
   approval before calling update_redmine_issue.
If the client supports MCP Apps, offer show_triage_board for a visual
Kanban view."""


@mcp.prompt(
    name="daily_standup",
    description="Summarize yesterday's activity and today's plan for a project.",
    tags={"issues", "read"},
)
def daily_standup(project_id: str) -> str:
    return f"""\
Prepare a stand-up summary for Redmine project '{project_id}'.

1. Call list_redmine_issues with project_id='{project_id}',
   sort='updated_on:desc' to find recently updated issues.
2. Call list_time_entries with project_id='{project_id}' for recent
   logged time.
3. Summarize in three sections:
   - Done: issues closed or moved forward in the last working day
   - In progress: open issues with recent activity, with assignees
   - Blocked / needs attention: stale high-priority issues
Keep it brief and reference issues as #id."""


@mcp.prompt(
    name="report_bug",
    description="File a well-formed bug report in a project.",
    tags={"issues", "write"},
)
def report_bug(project_id: str, summary: str) -> str:
    return f"""\
File a bug in Redmine project '{project_id}': {summary}

1. Call list_redmine_trackers and pick the bug tracker id; call
   list_redmine_issue_priorities for a sensible priority.
2. Draft the issue with:
   - subject: one line, imperative, specific
   - description: Steps to reproduce / Expected / Actual / Environment
3. Show me the draft first. After I approve, call create_redmine_issue
   with the agreed fields and report the new issue id and URL."""
