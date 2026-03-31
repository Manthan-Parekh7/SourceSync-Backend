from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from app.core.logging import get_logger
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.repository_schema import RepositoryListResponse, RepositoryResponse
from app.services.repo_service import RepoService, RepoServiceError

router = APIRouter(prefix="/repos", tags=["Repositories"])
logger = get_logger(__name__)


def _get_repo_service(db: Session = Depends(get_db)) -> RepoService:
    return RepoService(db)


def _extract_user_context(
    request: Request,
    x_auth_token: str | None = Header(
        default=None,
        alias="X-Auth-Token",
        description="Paste your authToken JWT here for manual testing (Swagger UI / Postman).",
    ),
) -> dict:
    """Extract orgId/userId from the authToken cookie or X-Auth-Token header."""
    auth_token = request.cookies.get("authToken")
    if not auth_token and x_auth_token and x_auth_token.strip():
        auth_token = x_auth_token.strip()

    if not auth_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authToken. Provide via cookie or X-Auth-Token header.",
        )

    import jwt as pyjwt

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

    if not org_id or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing orgId/userId",
        )
    role_value = str(payload.get("role", "")).strip().lower()

    if role_value == "benched":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: account is benched",
        )

    return {"org_id": str(org_id), "user_id": str(user_id), "role": role_value}


def _owner_context(
    request: Request,
    x_auth_token: str | None = Header(
        default=None,
        alias="X-Auth-Token",
        description="Paste your authToken JWT here for manual testing (Swagger UI / Postman).",
    ),
) -> dict:
    ctx = _extract_user_context(request=request, x_auth_token=x_auth_token)
    if ctx["role"] != "owner":
        logger.warning("repo_owner_required", org_id=ctx["org_id"], user_id=ctx["user_id"], role=ctx["role"])
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only org owners can manage repositories",
        )
    return ctx


@router.get(
    "",
    response_model=RepositoryListResponse,
    summary="List repositories for the authenticated org/user",
)
async def list_repositories(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    ctx: dict = Depends(_extract_user_context),
    service: RepoService = Depends(_get_repo_service),
) -> RepositoryListResponse:
    rows, total = service.list_repositories(user_id=ctx["org_id"], offset=offset, limit=limit)
    return RepositoryListResponse(
        items=[RepositoryResponse.model_validate(r) for r in rows],
        total=total,
    )


@router.get(
    "/{repo_id}",
    response_model=RepositoryResponse,
    summary="Get repository details (owner-scoped)",
)
async def get_repository(
    repo_id: uuid.UUID,
    ctx: dict = Depends(_extract_user_context),
    service: RepoService = Depends(_get_repo_service),
) -> RepositoryResponse:
    repo = service.get_repository(repo_id, user_id=ctx["org_id"])
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )
    return RepositoryResponse.model_validate(repo)


@router.delete(
    "/{repo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Disconnect a repository (owner-scoped)",
)
async def disconnect_repository(
    repo_id: uuid.UUID,
    ctx: dict = Depends(_owner_context),
    service: RepoService = Depends(_get_repo_service),
) -> None:
    deleted = await service.disconnect_repository(repo_id=repo_id, user_id=ctx["org_id"])
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )
