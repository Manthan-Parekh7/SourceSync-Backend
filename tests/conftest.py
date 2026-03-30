"""Shared pytest fixtures for the SourceSync test suite."""
from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.session import get_db
import app.main as main_module
from app.main import create_app
from app.models.github_installation import GitHubInstallation


# ── In-memory SQLite engine for tests ────────────────────────────────────────
TEST_DATABASE_URL = "sqlite://"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(
    bind=test_engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


@pytest.fixture(autouse=True)
def _create_tables() -> Generator[None, None, None]:
    """Create all tables before each test, drop after."""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide a transactional DB session scoped to one test."""
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient with the DB dependency overridden."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    # Lifespan startup creates tables using app.main.engine; point it at the test engine.
    main_module.engine = test_engine

    app = create_app()
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app, follow_redirects=False) as tc:
        yield tc


@pytest.fixture()
def mock_github_client() -> MagicMock:
    """Return a mock GitHubClient for unit tests."""
    mock = MagicMock()
    mock.create_webhook = AsyncMock(return_value={"id": 123456})
    mock.delete_webhook = AsyncMock(return_value=None)
    mock.get_repository = AsyncMock(return_value={"id": 1, "full_name": "owner/repo"})
    return mock


@pytest.fixture()
def mock_github_app_client() -> MagicMock:
    """Return a mock GitHubAppClient for GitHub App integration tests."""
    mock = MagicMock()
    mock.get_install_url = MagicMock(
        return_value="https://github.com/apps/test-app/installations/new"
    )
    mock.get_installation = AsyncMock(
        return_value={
            "account": {"login": "acme-org", "type": "Organization"},
            "id": 12345,
        }
    )
    mock.create_installation_token = AsyncMock(return_value="ghs_test_token")
    mock.list_installation_repositories = AsyncMock(
        return_value=[
            {
                "id": 1001,
                "full_name": "acme-org/private-repo",
                "private": True,
                "html_url": "https://github.com/acme-org/private-repo",
                "name": "private-repo",
            },
            {
                "id": 1002,
                "full_name": "acme-org/public-repo",
                "private": False,
                "html_url": "https://github.com/acme-org/public-repo",
                "name": "public-repo",
            },
        ]
    )
    mock.get_repository = AsyncMock(
        return_value={
            "id": 1001,
            "name": "private-repo",
            "full_name": "acme-org/private-repo",
            "private": True,
            "owner": {"login": "acme-org"},
            "url": "https://github.com/acme-org/private-repo",
        }
    )
    return mock


@pytest.fixture()
def sample_installation(db_session: Session) -> GitHubInstallation:
    """Create a GitHubInstallation row in the test DB."""
    row = GitHubInstallation(
        user_id="org-abc-123",
        installation_id=99999,
        account_login="acme-org",
    )
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    return row
