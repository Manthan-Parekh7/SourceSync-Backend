from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.schemas.event_schema import ProcessedEvent

logger = get_logger(__name__)


def process_pull_request_event(payload: dict[str, Any]) -> ProcessedEvent:
    """Extract meaningful data from a GitHub ``pull_request`` event payload."""
    action = payload.get("action", "unknown")
    pr = payload.get("pull_request", {})
    actor = pr.get("user", {}).get("login", "unknown")
    pr_title = pr.get("title", "Untitled PR")
    pr_number = pr.get("number", 0)
    state = pr.get("state", "unknown")
    merged = pr.get("merged", False)

    title = f"{actor} {action} PR #{pr_number}: {pr_title}"

    logger.info(
        "pull_request_event_processed",
        actor=actor,
        action=action,
        pr_number=pr_number,
    )

    return ProcessedEvent(
        event_type="pull_request",
        actor=actor,
        title=title,
        payload_json={
            "action": action,
            "pr_number": pr_number,
            "pr_title": pr_title,
            "state": state,
            "merged": merged,
            "head": pr.get("head", {}).get("ref", ""),
            "base": pr.get("base", {}).get("ref", ""),
            "html_url": pr.get("html_url", ""),
        },
    )
