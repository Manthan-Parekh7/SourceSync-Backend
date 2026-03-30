from __future__ import annotations

from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.github_installation import GitHubInstallation


class InstallationService:
    """Business logic for GitHub App installations."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def upsert_installation(
        self,
        *,
        user_id: str,
        installation_id: int,
        account_login: str,
    ) -> GitHubInstallation:
        existing = self.get_by_installation_id(installation_id)
        if existing is not None:
            existing.user_id = user_id
            existing.account_login = account_login
            self._db.commit()
            self._db.refresh(existing)
            return existing

        row = GitHubInstallation(
            user_id=user_id,
            installation_id=installation_id,
            account_login=account_login,
        )
        self._db.add(row)
        self._db.commit()
        self._db.refresh(row)
        return row

    def get_by_installation_id(self, installation_id: int) -> GitHubInstallation | None:
        return self._db.execute(
            select(GitHubInstallation).where(GitHubInstallation.installation_id == installation_id)
        ).scalar_one_or_none()

    def list_for_user(self, user_id: str) -> Sequence[GitHubInstallation]:
        return self._db.execute(
            select(GitHubInstallation)
            .where(GitHubInstallation.user_id == user_id)
            .order_by(GitHubInstallation.created_at.desc())
        ).scalars().all()

    def assert_user_owns_installation(self, *, user_id: str, installation_id: int) -> GitHubInstallation:
        row = self.get_by_installation_id(installation_id)
        if row is None or row.user_id != user_id:
            raise PermissionError("Installation does not belong to user")
        return row

    def delete_by_installation_id(self, installation_id: int) -> bool:
        """Delete an installation by its GitHub installation_id. Returns True if deleted, False if not found."""
        existing = self.get_by_installation_id(installation_id)
        if existing:
            self._db.delete(existing)
            self._db.commit()
            return True
        return False
