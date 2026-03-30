from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.integrations.github_app import GitHubAppClient, GitHubAppError
from app.integrations.github_client import GitHubClient
from app.models.repository import Repository

logger = get_logger(__name__)


class RepoServiceError(Exception):
    """Domain error raised by RepoService."""

    pass


class RepoService:
    """Business logic for managing connected repositories."""

    def __init__(self, db: Session, github_client: GitHubClient | None = None) -> None:
        self._db = db
        self._github = github_client or GitHubClient()

    def get_repository(self, repo_id: uuid.UUID, user_id: str | None = None) -> Repository | None:
        """Fetch a single repository by ID, optionally scoping to user_id."""
        if user_id is None:
            return self._db.get(Repository, repo_id)

        return self._db.execute(
            select(Repository).where(
                Repository.id == repo_id,
                Repository.connected_by_user_id == user_id,
            )
        ).scalar_one_or_none()

    def list_repositories(
        self, *, user_id: str, offset: int = 0, limit: int = 50
    ) -> tuple[Sequence[Repository], int]:
        """Return a paginated list of repositories owned by the user."""
        total = self._db.execute(
            select(Repository).where(Repository.connected_by_user_id == user_id)
        ).scalars().all()

        stmt = (
            select(Repository)
            .where(Repository.connected_by_user_id == user_id)
            .order_by(Repository.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = self._db.execute(stmt).scalars().all()
        return rows, len(total)

    async def disconnect_repository(self, repo_id: uuid.UUID, user_id: str) -> bool:
        """Remove webhook and delete the repository record (owner scoped)."""
        repo = self.get_repository(repo_id, user_id=user_id)
        if repo is None:
            return False

        if repo.webhook_id:
            try:
                await self._github.delete_webhook(
                    repo.owner, repo.repo_name, repo.webhook_id
                )
            except Exception:
                logger.warning(
                    "webhook_delete_failed",
                    repo_id=str(repo_id),
                    exc_info=True,
                )

        self._db.delete(repo)
        self._db.commit()
        logger.info("repository_disconnected", repo_id=str(repo_id))
        return True

    async def connect_private_repository(
        self,
        *,
        user_id: str,
        installation_id: int,
        owner: str,
        repo_name: str,
        github_app_client: GitHubAppClient,
    ) -> Repository:
        """Connect a private repository through a GitHub App installation."""
        repo_url = f"https://github.com/{owner}/{repo_name}"

        existing = self._db.execute(
            select(Repository).where(Repository.repo_url == repo_url)
        ).scalar_one_or_none()
        if existing is not None:
            if existing.connected_by_user_id != user_id:
                raise RepoServiceError("Repository already connected by another user")
            return existing

        try:
            repo_meta = await github_app_client.get_repository(
                installation_id,
                owner,
                repo_name,
            )
        except GitHubAppError as exc:
            raise RepoServiceError(f"Repository is not accessible via installation: {exc}")

        repo = Repository(
            owner=owner,
            repo_name=repo_name,
            repo_url=repo_url,
            integration_type="github_app",
            connected_by_user_id=user_id,
            installation_id=installation_id,
            is_private=bool(repo_meta.get("private", True)),
            webhook_id=None,
        )
        self._db.add(repo)
        self._db.commit()
        self._db.refresh(repo)
        logger.info(
            "private_repository_connected",
            repo_id=str(repo.id),
            repo=f"{owner}/{repo_name}",
            installation_id=installation_id,
            connected_by_user_id=user_id,
        )
        return repo
