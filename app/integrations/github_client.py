from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

GITHUB_API_BASE = "https://api.github.com"


class GitHubClientError(Exception):
    """Raised when a GitHub API call fails."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"GitHub API error {status_code}: {detail}")


class GitHubClient:
    """Thin wrapper around the GitHub REST API using *httpx*."""

    def __init__(self, token: str | None = None) -> None:
        settings = get_settings()
        self._token = token or settings.github_token
        self._webhook_base_url = settings.webhook_base_url
        self._webhook_secret = settings.github_webhook_secret

    # ── helpers ───────────────────────────────────────────────────

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._token and self._token.strip():
            headers["Authorization"] = f"Bearer {self._token.strip()}"
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{GITHUB_API_BASE}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(
                method,
                url,
                headers=self._headers(),
                json=json_body,
            )

        if response.status_code >= 400:
            logger.error(
                "github_api_error",
                status=response.status_code,
                body=response.text[:500],
                path=path,
            )
            raise GitHubClientError(response.status_code, response.text[:500])

        logger.info("github_api_success", method=method, path=path)
        return response.json()

    # ── public API ────────────────────────────────────────────────

    async def create_webhook(
        self,
        owner: str,
        repo: str,
    ) -> dict[str, Any]:
        """Register a webhook on a GitHub repository.

        Subscribes to: push, pull_request, issues, release.
        """
        path = f"/repos/{owner}/{repo}/hooks"
        body = {
            "name": "web",
            "active": True,
            "events": ["push", "pull_request", "issues", "release"],
            "config": {
                "url": f"{self._webhook_base_url}/webhooks/github",
                "content_type": "json",
                "secret": self._webhook_secret,
                "insecure_ssl": "0",
            },
        }

        result = await self._request("POST", path, json_body=body)
        logger.info(
            "webhook_created",
            owner=owner,
            repo=repo,
            hook_id=result.get("id"),
        )
        return result

    async def delete_webhook(
        self,
        owner: str,
        repo: str,
        hook_id: int,
    ) -> None:
        """Remove a webhook from a GitHub repository."""
        path = f"/repos/{owner}/{repo}/hooks/{hook_id}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.delete(
                f"{GITHUB_API_BASE}{path}",
                headers=self._headers(),
            )

        if response.status_code >= 400:
            logger.error(
                "github_delete_webhook_error",
                status=response.status_code,
                body=response.text[:500],
            )
            raise GitHubClientError(response.status_code, response.text[:500])

        logger.info("webhook_deleted", owner=owner, repo=repo, hook_id=hook_id)

    async def get_repository(self, owner: str, repo: str) -> dict[str, Any]:
        """Fetch repository metadata from GitHub."""
        result = await self._request("GET", f"/repos/{owner}/{repo}")
        return {
            "name": result.get("name"),
            "owner": {"login": result.get("owner", {}).get("login")},
            "url": result.get("html_url"),
            "private": result.get("private"),
            "full_name": result.get("full_name"),
            "id": result.get("id"),
        }

    async def get_events(
        self, owner: str, repo: str, per_page: int = 30
    ) -> list[dict[str, Any]]:
        """Fetch public events for a repository."""
        path = f"/repos/{owner}/{repo}/events?per_page={per_page}"
        # No auth needed for public repos, but using token raises limit to 5000/hr.
        # Check if auth headers cause 404 for private repos without access (which we want).
        # We will use the same _request method which includes the token if available.
        return await self._request("GET", path)
