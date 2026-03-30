from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import generate_app_jwt

logger = get_logger(__name__)

GITHUB_API_BASE = "https://api.github.com"


class GitHubAppError(Exception):
    """Raised for GitHub App integration failures."""


class GitHubAppConfigError(GitHubAppError):
    """Raised when GitHub App config is missing or invalid."""


class GitHubAppClient:
    """GitHub App client for JWT auth and installation-scoped API calls."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def get_install_url(self) -> str:
        """Return the GitHub App installation URL."""
        url = self._settings.github_app_install_url
        if not url:
            raise GitHubAppConfigError("GITHUB_APP_NAME is required to build install URL")
        return url

    def _private_key(self) -> str:
        """Load GitHub App private key from env string or file path."""
        if self._settings.github_app_private_key.strip():
            return self._settings.github_app_private_key.replace("\\n", "\n")

        if self._settings.github_app_private_key_path.strip():
            key_path = Path(self._settings.github_app_private_key_path)
            if not key_path.exists():
                raise GitHubAppConfigError("GITHUB_APP_PRIVATE_KEY_PATH does not exist")
            return key_path.read_text(encoding="utf-8")

        raise GitHubAppConfigError(
            "GitHub App private key is not configured. Set GITHUB_APP_PRIVATE_KEY or GITHUB_APP_PRIVATE_KEY_PATH"
        )

    def _app_id(self) -> str:
        app_id = self._settings.github_app_id.strip()
        if not app_id:
            raise GitHubAppConfigError("GITHUB_APP_ID is required")
        return app_id

    def app_jwt(self) -> str:
        """Generate GitHub App JWT — delegates to core/security.generate_app_jwt()."""
        return generate_app_jwt(
            app_id=self._app_id(),
            private_key=self._private_key(),
        )

    def _app_headers(self) -> dict[str, str]:
        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.app_jwt()}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    @staticmethod
    def _installation_headers(installation_token: str) -> dict[str, str]:
        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {installation_token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def _request_app(self, method: str, path: str, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{GITHUB_API_BASE}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(method, url, headers=self._app_headers(), json=json_body)
        if response.status_code >= 400:
            raise GitHubAppError(f"GitHub App API error {response.status_code}: {response.text[:500]}")
        if response.text.strip():
            return response.json()
        return {}

    async def _request_installation(
        self,
        method: str,
        path: str,
        installation_token: str,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{GITHUB_API_BASE}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(
                method,
                url,
                headers=self._installation_headers(installation_token),
                json=json_body,
            )
        if response.status_code >= 400:
            raise GitHubAppError(
                f"GitHub installation API error {response.status_code}: {response.text[:500]}"
            )
        if response.text.strip():
            return response.json()
        return {}

    async def get_installation(self, installation_id: int) -> dict[str, Any]:
        """Fetch installation metadata including account login."""
        return await self._request_app("GET", f"/app/installations/{installation_id}")

    async def create_installation_token(self, installation_id: int) -> str:
        """Create a short-lived installation access token."""
        result = await self._request_app(
            "POST",
            f"/app/installations/{installation_id}/access_tokens",
            json_body={},
        )
        token = result.get("token", "")
        if not token:
            raise GitHubAppError("Failed to create installation token")
        return token

    async def list_installation_repositories(self, installation_id: int) -> list[dict[str, Any]]:
        """List repositories available to the given installation."""
        token = await self.create_installation_token(installation_id)
        result = await self._request_installation("GET", "/installation/repositories?per_page=100", token)
        return result.get("repositories", [])

    async def get_repository(self, installation_id: int, owner: str, repo: str) -> dict[str, Any]:
        """Read repository metadata using an installation token."""
        token = await self.create_installation_token(installation_id)
        result = await self._request_installation("GET", f"/repos/{owner}/{repo}", token)
        return {
            "name": result.get("name"),
            "owner": {"login": result.get("owner", {}).get("login")},
            "url": result.get("html_url"),
            "private": result.get("private"),
            "full_name": result.get("full_name"),
            "id": result.get("id"),
        }
