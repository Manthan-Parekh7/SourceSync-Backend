from __future__ import annotations

import time
import jwt as pyjwt
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.integrations.github_app import GitHubAppClient, GitHubAppError
from app.schemas.github_app_schema import (
    GitHubConnectPrivateRepoRequest,
    GitHubConnectPrivateRepoResponse,
    GitHubInstallUrlResponse,
    GitHubInstallationCallbackResponse,
    GitHubInstallationRepoListResponse,
    GitHubInstallationRepoResponse,
    GitHubInstallationResponse,
)
from app.schemas.repository_schema import RepositoryResponse
from app.services.installation_service import InstallationService
from app.services.repo_service import RepoService, RepoServiceError
from app.core.config import get_settings
from app.core.logging import get_logger

router = APIRouter(prefix="/github", tags=["GitHub App"])
settings = get_settings()
logger = get_logger(__name__)


def _append_query(url: str, params: dict[str, str | None]) -> str:
    """Append query parameters to a URL, preserving any existing query string."""
    parsed = urlparse(url)
    query = dict(parse_qsl(parsed.query))
    query.update({k: v for k, v in params.items() if v is not None})
    new_query = urlencode(query)
    return urlunparse(parsed._replace(query=new_query))


def _get_installation_service(db: Session = Depends(get_db)) -> InstallationService:
    return InstallationService(db)


def _get_repo_service(db: Session = Depends(get_db)) -> RepoService:
    return RepoService(db)


def _get_github_app_client() -> GitHubAppClient:
    return GitHubAppClient()


def _owner_context(
    request: Request,
    x_auth_token: str | None = Header(
        default=None,
        alias="X-Auth-Token",
        description="Paste your authToken JWT here for manual testing (Swagger UI / Postman). "
                    "In production the frontend sends it via the authToken cookie instead.",
    ),
) -> dict:
    return _extract_user_context(request=request, x_auth_token=x_auth_token, require_owner=True)


# ── Auth helper ──────────────────────────────────────────────────────────────


def _extract_user_context(
    request: Request,
    x_auth_token: str | None = Header(
        default=None,
        alias="X-Auth-Token",
        description="Paste your authToken JWT here for manual testing (Swagger UI / Postman). "
                    "In production the frontend sends it via the authToken cookie instead.",
    ),
    *,
    require_owner: bool = False,
) -> dict:
    """Extract orgId and userId from the authToken JWT.

    Token sources (first non-empty wins):
      1. ``authToken`` cookie  — production browser flow
      2. ``X-Auth-Token`` header — Swagger UI / manual testing

    Returns a dict with 'org_id' and 'user_id'.
    """
    # 1. Cookie (production)
    auth_token = request.cookies.get("authToken")

    # 2. X-Auth-Token header (Swagger UI / Postman manual testing)
    if not auth_token and x_auth_token and x_auth_token.strip():
        auth_token = x_auth_token.strip()

    if not auth_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authToken. Provide via 'authToken' cookie or 'X-Auth-Token' header.",
        )

    try:
        payload = pyjwt.decode(auth_token, options={"verify_signature": False})
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authToken",
        )

    exp = payload.get("exp")
    if exp is not None and time.time() > float(exp):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="authToken expired",
        )

    org_id = payload.get("orgId")
    user_id = payload.get("userId")

    if not org_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing orgId",
        )
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing userId",
        )
    role_value = str(payload.get("role", "")).strip().lower()

    if role_value == "benched":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: account is benched",
        )

    if require_owner and role_value != "owner":
        logger.warning(
            "install_owner_required",
            role=role_value,
            org_id=org_id,
            user_id=user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only org owners can install the GitHub App",
        )

    return {"org_id": str(org_id), "user_id": str(user_id)}


def _extract_callback_context(
    request: Request,
    state: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    x_auth_token: str | None = Header(
        default=None,
        alias="X-Auth-Token",
        description="Optional JWT for API-style callback tests.",
    ),
) -> dict:
    """Resolve callback identity from state/user_id query, or auth token fallback.

    GitHub redirects cannot attach custom headers/cookies in many local test flows,
    so we accept ``state`` or ``user_id`` for installation callback binding.
    """
    if state and state.strip():
        state_value = state.strip()
        return {"org_id": state_value, "user_id": state_value}

    if user_id and user_id.strip():
        user_value = user_id.strip()
        return {"org_id": user_value, "user_id": user_value}

    return _extract_user_context(request=request, x_auth_token=x_auth_token)


# ── Routes ───────────────────────────────────────────────────────────────────


@router.get(
    "/install",
    response_model=GitHubInstallUrlResponse,
    summary="Get GitHub App installation URL (carries state=org_id)",
)
async def github_install_url(
    ctx: dict = Depends(_owner_context),
    app_client: GitHubAppClient = Depends(_get_github_app_client),
) -> GitHubInstallUrlResponse:
    """Return the install URL with the org_id embedded as OAuth state.

    This keeps the callback → database binding aligned to the authenticated org.
    """
    try:
        base_install_url = app_client.get_install_url()
    except GitHubAppError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    params = urlencode({"state": ctx["org_id"]})
    return GitHubInstallUrlResponse(install_url=f"{base_install_url}?{params}")


@router.post(
    "/install",
    status_code=status.HTTP_303_SEE_OTHER,
    summary="Initiate GitHub App installation (redirects to GitHub)",
    response_class=RedirectResponse,
)
async def github_install_redirect(
    ctx: dict = Depends(_owner_context),
    app_client: GitHubAppClient = Depends(_get_github_app_client),
) -> RedirectResponse:
    """Start the install flow and redirect the browser to GitHub.

    Returns a 303 redirect to the GitHub install URL with state=org_id.
    """
    try:
        base_install_url = app_client.get_install_url()
    except GitHubAppError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    params = urlencode({"state": ctx["org_id"]})
    install_url = f"{base_install_url}?{params}"
    return RedirectResponse(url=install_url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/callback", response_model=None)
async def github_install_callback(
    installation_id: int = Query(..., gt=0),
    redirect: bool = Query(default=True, description="Redirect to frontend after binding installation"),
    ctx: dict = Depends(_extract_callback_context),
    app_client: GitHubAppClient = Depends(_get_github_app_client),
    installation_service: InstallationService = Depends(_get_installation_service),
):
    try:
        installation = await app_client.get_installation(installation_id)
    except GitHubAppError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    account_login = installation.get("account", {}).get("login", "unknown")
    row = installation_service.upsert_installation(
        user_id=ctx["org_id"],
        installation_id=installation_id,
        account_login=account_login,
    )

    redirect_url = _append_query(
        settings.frontend_redirect_url,
        {
            "installation_id": str(row.installation_id),
            "account_login": row.account_login,
        },
    )

    if redirect:
        return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)

    return GitHubInstallationCallbackResponse(
        installation_id=row.installation_id,
        account_login=row.account_login,
    )


@router.get("/installations", response_model=list[GitHubInstallationResponse])
async def list_github_installations(
    ctx: dict = Depends(_extract_user_context),
    installation_service: InstallationService = Depends(_get_installation_service),
) -> list[GitHubInstallationResponse]:
    """List all GitHub App installations for the authenticated user's org.

    Paste your authToken JWT in the X-Auth-Token field for manual testing.
    In production, the frontend sends it via the authToken cookie.
    """
    return [
        GitHubInstallationResponse.model_validate(i)
        for i in installation_service.list_for_user(ctx["org_id"])
    ]


@router.get("/repos", response_model=GitHubInstallationRepoListResponse)
async def list_installation_repositories(
    installation_id: int = Query(..., gt=0),
    ctx: dict = Depends(_owner_context),
    app_client: GitHubAppClient = Depends(_get_github_app_client),
    installation_service: InstallationService = Depends(_get_installation_service),
) -> GitHubInstallationRepoListResponse:
    """List repositories accessible to a specific installation.

    The ``installation_id`` comes from the response of GET /github/installations.
    Paste your authToken JWT in the X-Auth-Token field for manual testing.
    """
    try:
        installation_service.assert_user_owns_installation(
            user_id=ctx["org_id"],
            installation_id=installation_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    try:
        repos = await app_client.list_installation_repositories(installation_id)
    except GitHubAppError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return GitHubInstallationRepoListResponse(
        items=[
            GitHubInstallationRepoResponse(
                id=r.get("id", 0),
                full_name=r.get("full_name", ""),
                private=bool(r.get("private", False)),
                html_url=r.get("html_url", ""),
            )
            for r in repos
        ]
    )


@router.post(
    "/repos/connect",
    response_model=GitHubConnectPrivateRepoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def connect_private_repository(
    body: GitHubConnectPrivateRepoRequest,
    ctx: dict = Depends(_owner_context),
    app_client: GitHubAppClient = Depends(_get_github_app_client),
    installation_service: InstallationService = Depends(_get_installation_service),
    repo_service: RepoService = Depends(_get_repo_service),
) -> GitHubConnectPrivateRepoResponse:
    """Connect (track) a specific repository from a GitHub App installation.

    Paste your authToken JWT in the X-Auth-Token field for manual testing.
    """
    try:
        installation_service.assert_user_owns_installation(
            user_id=ctx["org_id"],
            installation_id=body.installation_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    try:
        repo = await repo_service.connect_private_repository(
            user_id=ctx["org_id"],
            installation_id=body.installation_id,
            owner=body.owner,
            repo_name=body.repo_name,
            github_app_client=app_client,
        )
    except RepoServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return GitHubConnectPrivateRepoResponse(
        repository=RepositoryResponse.model_validate(repo)
    )
