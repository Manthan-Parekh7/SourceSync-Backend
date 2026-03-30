from __future__ import annotations

import asyncio
from typing import Any
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.models.repository import Repository
from app.services.github_service import GitHubService
from app.workers.celery_app import celery_app

logger = get_logger(__name__)

# Map GitHub Event Types (Polling) to Webhook Event Names
EVENT_TYPE_MAP = {
    "PushEvent": "push",
    "PullRequestEvent": "pull_request",
    "IssuesEvent": "issues",
}


@celery_app.task(
    name="app.workers.polling_worker.poll_public_repos",
    bind=True,
    max_retries=1,
)
def poll_public_repos(self: Any) -> dict[str, Any]:
    """Scheduled task: Poll public repositories for new events."""
    logger.info("polling_worker_start")

    github_service = GitHubService()

    db = SessionLocal()
    processed_count = 0

    try:
        # Fetch all public repositories
        repos = db.execute(
            select(Repository).where(
                Repository.is_private == False,
                Repository.integration_type == "public",
            )
        ).scalars().all()

        for repo in repos:
            try:
                # Run async GitHub client in this sync Celery task context.
                events = asyncio.run(github_service.fetch_events(repo.owner, repo.repo_name))

                for event in events:
                    gh_type = event.get("type", "")
                    webhook_type = EVENT_TYPE_MAP.get(gh_type)
                    
                    if not webhook_type:
                        continue

                    # GitHub event ID (string)
                    event_id = event.get("id")
                    if not event_id:
                        continue

                    # Construct payload
                    raw_payload = event.get("payload", {})
                    augmented_payload = raw_payload.copy()
                    
                    # Ensure repository info is present for event_worker extraction
                    if "repository" not in augmented_payload:
                        augmented_payload["repository"] = {
                            "name": repo.repo_name,
                            "owner": {"login": repo.owner}, 
                            "full_name": f"{repo.owner}/{repo.repo_name}",
                            "id": repo.id,
                        }
                    
                    if "sender" not in augmented_payload and "actor" in event:
                         augmented_payload["sender"] = event["actor"]

                    # Enqueue processing task using task name to avoid circular import
                    celery_app.send_task(
                        "app.workers.event_worker.process_github_event",
                        args=[webhook_type, augmented_payload, str(event_id)],
                    )
                    processed_count += 1
            
            except Exception as e:
                logger.error("polling_repo_error", repo=repo.repo_url, error=str(e))
                continue

    finally:
        db.close()

    return {"status": "ok", "processed": processed_count}
