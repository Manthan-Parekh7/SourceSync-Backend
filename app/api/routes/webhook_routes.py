from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.session import get_db
from app.services.installation_service import InstallationService
from app.services.webhook_service import WebhookService, WebhookVerificationError

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])
logger = get_logger(__name__)


@router.post(
    "/github",
    status_code=status.HTTP_200_OK,
    summary="Receive GitHub webhook events",
)
async def github_webhook(
    request: Request,
    x_hub_signature_256: str = Header(..., alias="X-Hub-Signature-256"),
    x_github_event: str = Header(..., alias="X-GitHub-Event"),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Universal GitHub App webhook ingestion gate.

    1. Read raw body.
    2. Short-circuit GitHub ``ping`` events immediately (no processing needed).
    3. Verify HMAC-SHA256 signature.
    4. Resolve ``installation_id`` → organisation context.
    5. Enqueue event for async Celery processing.
    6. Return 200 immediately.
    """
    body = await request.body()
    delivery_id = request.headers.get("X-GitHub-Delivery", "unknown")

    # ── Short-circuit: GitHub ping event ──────────────────────────────
    # GitHub fires a ping when a new webhook is first configured.
    # It carries no installation context and requires no processing.
    if x_github_event == "ping":
        logger.info("webhook_ping_received", delivery=delivery_id)
        return {"status": "pong", "event": "ping"}

    webhook_service = WebhookService()

    # ── Signature verification ───────────────────────────────────────
    try:
        webhook_service.verify_payload(
            payload=body,
            signature=x_hub_signature_256,
        )
    except WebhookVerificationError:
        logger.warning(
            "webhook_signature_rejected",
            event_type=x_github_event,
            delivery=delivery_id,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    # ── Parse JSON payload ────────────────────────────────────────────
    payload = await request.json()

    # Handle installation lifecycle webhooks.
    # NOTE: installation.created arrives AFTER the callback has already saved the record
    # with the correct user_id from JWT state. We don't infer user_id from GitHub login
    # to avoid mismatches with internal user tracking.
    if x_github_event == "installation":
        action = str(payload.get("action", "")).lower()
        installation_payload = payload.get("installation", {})
        installation_id_raw = installation_payload.get("id")

        if isinstance(installation_id_raw, int):
            installation_service = InstallationService(db)

            if action == "deleted":
                deleted = installation_service.delete_by_installation_id(installation_id_raw)
                logger.info(
                    "installation_deleted_from_webhook",
                    installation_id=installation_id_raw,
                    deleted=deleted,
                    delivery=delivery_id,
                )
            elif action == "created":
                # Installation.created arrives after callback has already saved it.
                # Look it up to verify it exists; don't re-save with inferred user_id.
                existing = installation_service.get_by_installation_id(installation_id_raw)
                if existing is not None:
                    logger.info(
                        "installation_created_webhook_already_exists",
                        installation_id=installation_id_raw,
                        user_id=existing.user_id,
                        delivery=delivery_id,
                    )
                else:
                    # Rare: webhook arrived before callback. Log but don't save
                    # (user_id cannot be reliably inferred from GitHub data at this point).
                    logger.warning(
                        "installation_created_webhook_no_callback_yet",
                        installation_id=installation_id_raw,
                        delivery=delivery_id,
                        note="callback should have run first with correct user_id",
                    )

    installation_id = payload.get("installation", {}).get("id")

    # ── Resolve installation → org context ──────────────────────────────
    if installation_id is not None:
        installation_service = InstallationService(db)
        installation_row = installation_service.get_by_installation_id(int(installation_id))
        if installation_row is None:
            # Installation not yet bound (e.g. GitHub App installed but callback not yet processed)
            logger.warning(
                "webhook_unknown_installation",
                installation_id=installation_id,
                event_type=x_github_event,
                delivery=delivery_id,
            )
            return {"status": "ignored", "reason": "unknown installation"}

        # Inject SourceSync org context into the payload for the worker
        payload.setdefault("_sourcesync", {})
        payload["_sourcesync"]["installation_id"] = int(installation_id)
        payload["_sourcesync"]["user_id"] = installation_row.user_id
        payload["_sourcesync"]["account_login"] = installation_row.account_login

        logger.info(
            "webhook_installation_resolved",
            installation_id=installation_id,
            account_login=installation_row.account_login,
            user_id=installation_row.user_id,
            event_type=x_github_event,
            delivery=delivery_id,
        )
    else:
        logger.warning(
            "webhook_no_installation_id",
            event_type=x_github_event,
            delivery=delivery_id,
        )

    logger.info(
        "webhook_received",
        event_type=x_github_event,
        delivery=delivery_id,
    )

    # ── Enqueue ─────────────────────────────────────────────────────────────
    task_id = webhook_service.enqueue_event(
        event_type=x_github_event,
        payload=payload,
        github_event_id=delivery_id if delivery_id != "unknown" else None,
    )

    return {"status": "accepted", "task_id": task_id}
