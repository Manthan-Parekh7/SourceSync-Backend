from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.utils.signature_verifier import verify_github_signature

logger = get_logger(__name__)


class WebhookVerificationError(Exception):
    """Raised when webhook signature verification fails."""

    pass


class WebhookService:
    """Handles webhook payload validation and dispatch to the task queue."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def verify_payload(self, *, payload: bytes, signature: str) -> None:
        """Verify the webhook signature. Raises on failure."""
        is_valid = verify_github_signature(
            payload=payload,
            secret=self._settings.github_webhook_secret,
            signature_header=signature,
        )
        if not is_valid:
            logger.warning("webhook_verification_failed")
            raise WebhookVerificationError("Invalid webhook signature")

        logger.info("webhook_signature_verified")

    def enqueue_event(
        self,
        *,
        event_type: str,
        payload: dict[str, Any],
        github_event_id: str | None = None,
    ) -> str:
        """Push the event payload onto the Celery task queue.

        Returns the Celery task ID.
        """
        from app.workers.celery_app import celery_app
        import uuid

        event_id_str = github_event_id or str(uuid.uuid4())

        # Use Celery task name instead of direct import to avoid circular dependency.
        task = celery_app.send_task(
            "app.workers.event_worker.process_github_event",
            args=[event_type, payload, event_id_str],
        )
        logger.info(
            "event_enqueued",
            event_type=event_type,
            task_id=task.id,
            github_event_id=event_id_str,
        )
        return task.id
