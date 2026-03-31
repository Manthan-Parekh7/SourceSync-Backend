"""Integration tests for the SourceSync API endpoints."""
from __future__ import annotations

import hashlib
import hmac
import json
import jwt as pyjwt
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.github_installation import GitHubInstallation


def _make_auth_cookie(org_id: str = "user-1", user_id: str = "uid-1", role: str = "MEMBER") -> dict:
    """Build an authToken cookie containing a JWT with orgId/userId/role."""
    token = pyjwt.encode(
        {"orgId": org_id, "userId": user_id, "role": role},
        "test-secret",
        algorithm="HS256",
    )
    return {"authToken": token}


class TestHealthEndpoint:

    def test_health(self, client: TestClient) -> None:
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"


class TestSessionEndpoint:

    def test_session_returns_context(self, client: TestClient) -> None:
        response = client.post("/session", cookies=_make_auth_cookie())
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["org_id"] == "user-1"


class TestRepoRoutes:

    def test_list_repositories_empty(self, client: TestClient) -> None:
        response = client.get("/repos", cookies=_make_auth_cookie())
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    def test_get_repository_not_found(self, client: TestClient) -> None:
        import uuid

        response = client.get(f"/repos/{uuid.uuid4()}", cookies=_make_auth_cookie())
        assert response.status_code == 404

    def test_delete_repository_requires_owner(self, client: TestClient) -> None:
        import uuid

        response = client.delete(f"/repos/{uuid.uuid4()}", cookies=_make_auth_cookie(role="MEMBER"))
        assert response.status_code == 403


class TestActivityRoutes:

    def test_events_repo_not_found(self, client: TestClient) -> None:
        import uuid

        response = client.get(f"/repos/{uuid.uuid4()}/events", cookies=_make_auth_cookie())
        assert response.status_code == 404


class TestGitHubAppRoutes:

    @patch("app.api.routes.github_auth_routes.GitHubAppClient")
    def test_get_install_url(self, mock_cls: MagicMock, client: TestClient) -> None:
        mock_instance = MagicMock()
        mock_instance.get_install_url.return_value = "https://github.com/apps/sourcesync/installations/new"
        mock_cls.return_value = mock_instance

        response = client.get("/github/install", cookies=_make_auth_cookie(role="OWNER"))
        assert response.status_code == 200
        install_url = response.json()["install_url"]
        assert "install_url" in response.json()
        assert "state=user-1" in install_url

    @patch("app.api.routes.github_auth_routes.GitHubAppClient")
    def test_install_callback_and_list_installations(
        self, mock_cls: MagicMock, client: TestClient
    ) -> None:
        mock_instance = MagicMock()
        mock_instance.get_installation = AsyncMock(
            return_value={"account": {"login": "acme-org"}}
        )
        mock_cls.return_value = mock_instance

        callback = client.get(
            "/github/callback?installation_id=12345&redirect=false",
            cookies=_make_auth_cookie(role="OWNER"),
        )
        assert callback.status_code == 200
        assert callback.json()["installation_id"] == 12345

        listing = client.get("/github/installations", cookies=_make_auth_cookie())
        assert listing.status_code == 200
        assert len(listing.json()) == 1

    @patch("app.api.routes.github_auth_routes.GitHubAppClient")
    def test_list_installation_repositories(
        self, mock_cls: MagicMock, client: TestClient
    ) -> None:
        mock_instance = MagicMock()
        mock_instance.get_installation = AsyncMock(
            return_value={"account": {"login": "acme-org"}}
        )
        mock_instance.list_installation_repositories = AsyncMock(
            return_value=[
                {
                    "id": 1,
                    "full_name": "acme/private-repo",
                    "private": True,
                    "html_url": "https://github.com/acme/private-repo",
                }
            ]
        )
        mock_cls.return_value = mock_instance

        client.get(
            "/github/callback?installation_id=456&redirect=false",
            cookies=_make_auth_cookie(role="OWNER"),
        )
        response = client.get(
            "/github/repos?installation_id=456",
            cookies=_make_auth_cookie(role="OWNER"),
        )
        assert response.status_code == 200
        assert response.json()["items"][0]["private"] is True

    @patch("app.api.routes.github_auth_routes.GitHubAppClient")
    def test_list_installation_repositories_requires_owner(
        self, mock_cls: MagicMock, client: TestClient
    ) -> None:
        mock_instance = MagicMock()
        mock_instance.get_installation = AsyncMock(
            return_value={"account": {"login": "acme-org"}}
        )
        mock_instance.list_installation_repositories = AsyncMock(return_value=[])
        mock_cls.return_value = mock_instance

        client.get(
            "/github/callback?installation_id=999&redirect=false",
            cookies=_make_auth_cookie(role="OWNER"),
        )
        response = client.get(
            "/github/repos?installation_id=999",
            cookies=_make_auth_cookie(role="MEMBER"),
        )
        assert response.status_code == 403

    @patch("app.api.routes.github_auth_routes.GitHubAppClient")
    def test_post_install_redirects_to_github(
        self, mock_cls: MagicMock, client: TestClient
    ) -> None:
        mock_instance = MagicMock()
        mock_instance.get_install_url.return_value = "https://github.com/apps/sourcesync/installations/new"
        mock_cls.return_value = mock_instance

        response = client.post(
            "/github/install",
            cookies=_make_auth_cookie(role="OWNER"),
            allow_redirects=False,
        )

        assert response.status_code == 303
        location = response.headers["location"]
        assert location.startswith("https://github.com/apps/sourcesync/installations/new")
        assert "state=user-1" in location

    @patch("app.api.routes.github_auth_routes.GitHubAppClient")
    def test_post_install_denied_for_non_owner(
        self, mock_cls: MagicMock, client: TestClient
    ) -> None:
        mock_instance = MagicMock()
        mock_instance.get_install_url.return_value = "https://github.com/apps/sourcesync/installations/new"
        mock_cls.return_value = mock_instance

        response = client.post(
            "/github/install",
            cookies=_make_auth_cookie(role="MEMBER"),
            allow_redirects=False,
        )

        assert response.status_code == 403
        assert "owner" in response.json()["detail"].lower()


class TestWebhookRoutes:

    @staticmethod
    def _signature(payload: bytes, secret: str = "") -> str:
        digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        return f"sha256={digest}"

    @patch("app.api.routes.webhook_routes.WebhookService.enqueue_event")
    @patch("app.api.routes.webhook_routes.WebhookService.verify_payload")
    def test_installation_created_webhook_verifies_existing(
        self,
        mock_verify: MagicMock,
        mock_enqueue: MagicMock,
        client: TestClient,
        db_session: Session,
    ) -> None:
        """Webhook installation.created should verify the callback already saved it and not overwrite user_id."""
        mock_verify.return_value = None
        mock_enqueue.return_value = "task-123"

        # Pre-populate the DB as if callback already ran
        row = GitHubInstallation(
            user_id="org-abc-123",
            installation_id=119691517,
            account_login="acme-org",
        )
        db_session.add(row)
        db_session.commit()

        payload_obj = {
            "action": "created",
            "installation": {
                "id": 119691517,
                "account": {"login": "acme-org"},
            },
            "sender": {"login": "someone-else"},
        }
        payload = json.dumps(payload_obj).encode("utf-8")

        response = client.post(
            "/webhooks/github",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "installation",
                "X-GitHub-Delivery": "delivery-1",
                "X-Hub-Signature-256": self._signature(payload),
            },
        )

        assert response.status_code == 200
        assert response.json()["status"] == "accepted"  # Event is enqueued

        # Should NOT have changed the user_id (it stays as from callback)
        # This is the KEY fix: we don't infer user_id from GitHub sender
        updated = db_session.query(GitHubInstallation).filter_by(installation_id=119691517).first()
        assert updated is not None
        assert updated.user_id == "org-abc-123"  # Original from callback, not changed to "someone-else"
        assert updated.account_login == "acme-org"

    @patch("app.api.routes.webhook_routes.WebhookService.enqueue_event")
    @patch("app.api.routes.webhook_routes.WebhookService.verify_payload")
    def test_installation_deleted_webhook_deletes_installation(
        self,
        mock_verify: MagicMock,
        mock_enqueue: MagicMock,
        client: TestClient,
        db_session: Session,
    ) -> None:
        mock_verify.return_value = None
        mock_enqueue.return_value = "task-123"

        row = GitHubInstallation(
            user_id="acme-org",
            installation_id=119691517,
            account_login="acme-org",
        )
        db_session.add(row)
        db_session.commit()

        payload_obj = {
            "action": "deleted",
            "installation": {
                "id": 119691517,
                "account": {"login": "acme-org"},
            },
            "sender": {"login": "acme-org"},
        }
        payload = json.dumps(payload_obj).encode("utf-8")

        response = client.post(
            "/webhooks/github",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "installation",
                "X-GitHub-Delivery": "delivery-2",
                "X-Hub-Signature-256": self._signature(payload),
            },
        )

        assert response.status_code == 200
        assert response.json()["status"] == "ignored"

        deleted = db_session.query(GitHubInstallation).filter_by(installation_id=119691517).first()
        assert deleted is None
