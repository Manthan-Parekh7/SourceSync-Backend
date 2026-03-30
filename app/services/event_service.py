from __future__ import annotations

import uuid
from typing import Any, Sequence

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.repo_event import RepoEvent
from app.models.repository import Repository
from app.schemas.event_schema import ProcessedEvent

logger = get_logger(__name__)


class EventService:
    """Business logic for storing and querying repository events."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def store_event(
        self,
        *,
        repo_owner: str,
        repo_name: str,
        event: ProcessedEvent,
        github_event_id: str,
    ) -> RepoEvent | None:
        """Persist a processed event linked to its repository.

        Returns ``None`` when the repository is not found.
        """
        repo = self._db.execute(
            select(Repository).where(
                Repository.owner == repo_owner,
                Repository.repo_name == repo_name,
            )
        ).scalar_one_or_none()

        if repo is None:
            logger.warning(
                "event_repository_not_found",
                owner=repo_owner,
                repo_name=repo_name,
            )
            return None

        # Check for duplicates (Idempotency)
        existing = self._db.execute(
            select(RepoEvent).where(RepoEvent.github_event_id == github_event_id)
        ).scalar_one_or_none()

        if existing:
            logger.info("event_already_processed", github_event_id=github_event_id)
            return existing

        db_event = RepoEvent(
            repository_id=repo.id,
            event_type=event.event_type,
            actor=event.actor,
            title=event.title,
            payload_json=event.payload_json,
            github_event_id=github_event_id,
        )

        self._db.add(db_event)
        try:
            self._db.commit()
            self._db.refresh(db_event)
        except Exception:
            self._db.rollback()
            # Double check in case of race condition
            return self._db.execute(
                select(RepoEvent).where(RepoEvent.github_event_id == github_event_id)
            ).scalar_one_or_none()

        logger.info(
            "event_stored",
            event_id=str(db_event.id),
            event_type=event.event_type,
            repo=f"{repo_owner}/{repo_name}",
            github_id=github_event_id,
        )
        return db_event

    def get_events_for_repo(
        self,
        repo_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[RepoEvent], int]:
        """Return paginated events for a given repository."""
        total: int = self._db.execute(
            select(func.count()).select_from(RepoEvent).where(
                RepoEvent.repository_id == repo_id
            )
        ).scalar_one()

        stmt = (
            select(RepoEvent)
            .where(RepoEvent.repository_id == repo_id)
            .order_by(RepoEvent.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = self._db.execute(stmt).scalars().all()
        return rows, total
