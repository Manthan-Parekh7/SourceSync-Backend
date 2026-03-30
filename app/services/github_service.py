from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.integrations.github_client import GitHubClient

logger = get_logger(__name__)


class GitHubService:
    """Higher-level service that orchestrates GitHub API interactions."""

    def __init__(self, github_client: GitHubClient | None = None) -> None:
        self._client = github_client or GitHubClient()

    async def validate_repository(self, owner: str, repo: str) -> dict[str, Any]:
        """Verify a repository exists on GitHub and return its metadata."""
        return await self._client.get_repository(owner, repo)

    async def fetch_events(self, owner: str, repo: str) -> list[dict[str, Any]]:
        """Fetch recent events for a repository from GitHub API."""
        return await self._client.get_events(owner, repo)
