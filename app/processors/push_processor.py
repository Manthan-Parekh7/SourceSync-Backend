from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.schemas.event_schema import ProcessedEvent

logger = get_logger(__name__)


def process_push_event(payload: dict[str, Any]) -> ProcessedEvent:
    """Extract meaningful data from a GitHub ``push`` event payload."""
    pusher = payload.get("pusher", {}).get("name", "unknown")
    ref = payload.get("ref", "")
    branch = ref.replace("refs/heads/", "") if ref.startswith("refs/heads/") else ref
    commits = payload.get("commits", [])
    commit_count = len(commits)
    repo_full = payload.get("repository", {}).get("full_name", "unknown")

    title = f"{pusher} pushed {commit_count} commit(s) to {branch}"

    logger.info(
        "push_event_processed",
        actor=pusher,
        branch=branch,
        commits=commit_count,
        repo=repo_full,
    )

    return ProcessedEvent(
        event_type="push",
        actor=pusher,
        title=title,
        payload_json={
            "branch": branch,
            "commit_count": commit_count,
            "commits": [
                {
                    "id": c.get("id", "")[:8],
                    "message": c.get("message", ""),
                    "author": c.get("author", {}).get("name", "unknown"),
                }
                for c in commits[:10]  # cap stored commits
            ],
            "compare": payload.get("compare", ""),
        },
    )
