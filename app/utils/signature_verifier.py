from __future__ import annotations

import hashlib
import hmac

from app.core.logging import get_logger

logger = get_logger(__name__)


def verify_github_signature(
    *,
    payload: bytes,
    secret: str,
    signature_header: str,
) -> bool:
    """Verify the ``X-Hub-Signature-256`` header from GitHub.

    Args:
        payload: Raw request body bytes.
        secret: Shared webhook secret.
        signature_header: Value of the ``X-Hub-Signature-256`` header.

    Returns:
        ``True`` when the HMAC matches.
    """
    if not signature_header or not signature_header.startswith("sha256="):
        logger.warning("webhook_signature_missing_or_malformed")
        return False

    expected = hmac.new(
        key=secret.encode("utf-8"),
        msg=payload,
        digestmod=hashlib.sha256,
    ).hexdigest()

    is_valid = hmac.compare_digest(f"sha256={expected}", signature_header)

    if not is_valid:
        logger.warning("webhook_signature_mismatch")

    return is_valid
