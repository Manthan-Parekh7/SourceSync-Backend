from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.schemas.event_schema import ProcessedEvent

logger = get_logger(__name__)


def process_issue_event(payload: dict[str, Any]) -> ProcessedEvent:
    """Extract meaningful data from a GitHub ``issues`` event payload."""
    action = payload.get("action", "unknown")
    issue = payload.get("issue", {})
    actor = issue.get("user", {}).get("login", "unknown")
    issue_title = issue.get("title", "Untitled Issue")
    issue_number = issue.get("number", 0)
    state = issue.get("state", "unknown")
    labels = [lbl.get("name", "") for lbl in issue.get("labels", [])]

    title = f"{actor} {action} issue #{issue_number}: {issue_title}"

    logger.info(
        "issue_event_processed",
        actor=actor,
        action=action,
        issue_number=issue_number,
    )

    return ProcessedEvent(
        event_type="issues",
        actor=actor,
        title=title,
        payload_json={
            "action": action,
            "issue_number": issue_number,
            "issue_title": issue_title,
            "state": state,
            "labels": labels,
            "html_url": issue.get("html_url", ""),
        },
    )
