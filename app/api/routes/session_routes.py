from __future__ import annotations

import time
import jwt as pyjwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

router = APIRouter(tags=["Session"])


def _extract_user_context(
    request: Request,
    x_auth_token: str | None = Header(
        default=None,
        alias="X-Auth-Token",
        description="Paste your authToken JWT here for manual testing (Swagger UI / Postman). In production the frontend sends it via the authToken cookie instead.",
    ),
) -> dict:
    """Extract orgId and userId from the authToken JWT.

    Token sources (first non-empty wins):
      1. authToken cookie — production browser flow
      2. X-Auth-Token header — Swagger UI / manual testing
    """
    auth_token = request.cookies.get("authToken")
    if not auth_token and x_auth_token and x_auth_token.strip():
        auth_token = x_auth_token.strip()

    if not auth_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authToken. Provide via cookie or X-Auth-Token header.",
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

    if not org_id or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing orgId/userId",
        )

    return {"org_id": str(org_id), "user_id": str(user_id), "raw": payload}


@router.post("/session", summary="Validate auth token and return session context")
async def session(ctx: dict = Depends(_extract_user_context)) -> dict:
    """Lightweight session endpoint for frontends expecting /session.

    Returns org_id/user_id if the auth token is valid.
    """
    return {
        "status": "ok",
        "org_id": ctx["org_id"],
        "user_id": ctx["user_id"],
    }
