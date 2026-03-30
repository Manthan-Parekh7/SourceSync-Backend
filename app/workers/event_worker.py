from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.models.github_installation import GitHubInstallation
from app.processors.issue_processor import process_issue_event
from app.processors.pull_request_processor import process_pull_request_event
from app.processors.push_processor import process_push_event
from app.schemas.event_schema import ProcessedEvent
from app.services.event_service import EventService
from app.workers.celery_app import celery_app

logger = get_logger(__name__)

# Registry of supported event types → processor functions
_PROCESSORS: dict[str, Any] = {
    "push": process_push_event,
    "pull_request": process_pull_request_event,
    "issues": process_issue_event,
}


@celery_app.task(
    name="app.workers.event_worker.process_github_event",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def process_github_event(
    self: Any,
    event_type: str,
    payload: dict[str, Any],
    github_event_id: str,
) -> dict[str, str]:
    """Celery task: process a single GitHub webhook event.

    Steps:
        1. Extract org context from _sourcesync metadata injected by the webhook route.
        2. Select the correct processor based on *event_type*.
        3. Extract structured data from the raw payload.
        4. Persist the event via *EventService*.
    """
    # ── Extract multi-tenant org context ─────────────────────────────────────
    sourcesync_meta: dict[str, Any] = payload.get("_sourcesync", {})
    installation_id: int | None = sourcesync_meta.get("installation_id")
    user_id: str | None = sourcesync_meta.get("user_id")
    account_login: str | None = sourcesync_meta.get("account_login")

    # If account_login is missing from meta, look it up from DB for richer logging
    if installation_id is not None and account_login is None:
        _db = SessionLocal()
        try:
            row = _db.get(GitHubInstallation, None)
            if row is None:
                from sqlalchemy import select
                row = _db.execute(
                    select(GitHubInstallation).where(
                        GitHubInstallation.installation_id == installation_id
                    )
                ).scalar_one_or_none()
            if row:
                account_login = row.account_login
                user_id = user_id or row.user_id
        except Exception:
            pass
        finally:
            _db.close()

    logger.info(
        "event_worker_start",
        event_type=event_type,
        task_id=self.request.id,
        github_event_id=github_event_id,
        installation_id=installation_id,
        user_id=user_id,
        account_login=account_login,
    )

    # ── Select processor ─────────────────────────────────────────────────────
    processor = _PROCESSORS.get(event_type)
    if processor is None:
        logger.warning("unsupported_event_type", event_type=event_type)
        return {"status": "skipped", "reason": f"unsupported event type: {event_type}"}

    try:
        processed: ProcessedEvent = processor(payload)
    except Exception as exc:
        logger.error("event_processing_error", event_type=event_type, exc_info=True)
        raise self.retry(exc=exc)

    # ── Extract repo owner/name from payload ─────────────────────────────────
    repo_data = payload.get("repository", {})
    repo_owner = repo_data.get("owner", {}).get("login", "") or repo_data.get(
        "owner", {}
    ).get("name", "")
    repo_name = repo_data.get("name", "")

    if not repo_owner or not repo_name:
        logger.warning("event_missing_repo_info", event_type=event_type)
        return {"status": "skipped", "reason": "missing repository info in payload"}

    # ── Persist — fresh DB session scoped to this task ───────────────────────
    db = SessionLocal()
    try:
        service = EventService(db)
        db_event = service.store_event(
            repo_owner=repo_owner,
            repo_name=repo_name,
            event=processed,
            github_event_id=github_event_id,
        )
        if db_event is None:
            logger.warning(
                "event_repository_not_tracked",
                repo=f"{repo_owner}/{repo_name}",
                installation_id=installation_id,
                account_login=account_login,
            )
            return {"status": "skipped", "reason": "repository not connected"}

        logger.info(
            "event_worker_done",
            event_id=str(db_event.id),
            event_type=event_type,
            repo=f"{repo_owner}/{repo_name}",
            installation_id=installation_id,
            account_login=account_login,
        )
        return {"status": "ok", "event_id": str(db_event.id)}
    except Exception as exc:
        logger.error("event_store_error", exc_info=True)
        db.rollback()
        raise self.retry(exc=exc)
    finally:
        db.close()
