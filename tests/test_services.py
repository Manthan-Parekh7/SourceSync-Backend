"""Tests for RepoService business logic."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.orm import Session

from app.services.repo_service import RepoService, RepoServiceError


class TestRepoService:

    def test_get_repository_not_found(
        self, db_session: Session, mock_github_client: MagicMock
    ) -> None:
        import uuid

        service = RepoService(db_session, github_client=mock_github_client)
        assert service.get_repository(uuid.uuid4(), user_id="user-1") is None

    def test_list_repositories_empty(
        self, db_session: Session, mock_github_client: MagicMock
    ) -> None:
        service = RepoService(db_session, github_client=mock_github_client)
        rows, total = service.list_repositories(user_id="user-1")
        assert total == 0
        assert rows == []

    @pytest.mark.asyncio
    async def test_connect_private_repository_success(
        self, db_session: Session, mock_github_client: MagicMock
    ) -> None:
        service = RepoService(db_session, github_client=mock_github_client)
        mock_app_client = MagicMock()
        mock_app_client.get_repository = AsyncMock(
            return_value={"private": True}
        )

        repo = await service.connect_private_repository(
            user_id="user-1",
            installation_id=123,
            owner="acme",
            repo_name="private-repo",
            github_app_client=mock_app_client,
        )

        assert repo.integration_type == "github_app"
        assert repo.connected_by_user_id == "user-1"
        assert repo.installation_id == 123
        assert repo.is_private is True
