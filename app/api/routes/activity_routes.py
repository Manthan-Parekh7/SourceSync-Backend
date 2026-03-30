from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.event_schema import EventListResponse, EventResponse
from app.services.event_service import EventService
from app.services.repo_service import RepoService

router = APIRouter(tags=["Activity"])


def _get_event_service(db: Session = Depends(get_db)) -> EventService:
    return EventService(db)


def _get_repo_service(db: Session = Depends(get_db)) -> RepoService:
    return RepoService(db)


def _extract_user_context(
    request: Request,
    x_auth_token: str | None = Header(default=None, alias="X-Auth-Token"),
) -> dict:
    auth_token = request.cookies.get("authToken")
    if not auth_token and x_auth_token and x_auth_token.strip():
        auth_token = x_auth_token.strip()

    if not auth_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authToken")

    import jwt as pyjwt

    try:
        payload = pyjwt.decode(auth_token, options={"verify_signature": False})
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authToken")

    exp = payload.get("exp")
    if exp is not None and time.time() > float(exp):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="authToken expired")

    org_id = payload.get("orgId")
    user_id = payload.get("userId")
    if not org_id or not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token: missing orgId/userId")
    if payload.get("role") == "BENCHED":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied: account is benched")

    return {"org_id": str(org_id), "user_id": str(user_id)}


@router.get(
    "/repos/{repo_id}/events",
    response_model=EventListResponse,
    summary="Get repository activity feed",
)
async def get_repo_events(
    repo_id: uuid.UUID,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    ctx: dict = Depends(_extract_user_context),
    repo_service: RepoService = Depends(_get_repo_service),
    event_service: EventService = Depends(_get_event_service),
) -> EventListResponse:
    repo = repo_service.get_repository(repo_id, user_id=ctx["org_id"])
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )

    rows, total = event_service.get_events_for_repo(
        repo_id,
        offset=offset,
        limit=limit,
    )

    return EventListResponse(
        items=[EventResponse.model_validate(e) for e in rows],
        total=total,
    )
