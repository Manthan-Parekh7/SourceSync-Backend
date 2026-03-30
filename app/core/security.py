from __future__ import annotations

import hashlib
import hmac
import secrets
import time

import jwt


def generate_webhook_secret(length: int = 32) -> str:
    """Generate a cryptographically secure webhook secret."""
    return secrets.token_hex(length)


def verify_signature(*, payload: bytes, secret: str, signature: str) -> bool:
    """Verify a GitHub HMAC-SHA256 webhook signature.

    Args:
        payload: Raw request body bytes.
        secret: The shared webhook secret.
        signature: The ``X-Hub-Signature-256`` header value.

    Returns:
        True when the signature is valid.
    """
    if not signature.startswith("sha256="):
        return False

    expected = hmac.new(
        key=secret.encode("utf-8"),
        msg=payload,
        digestmod=hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(f"sha256={expected}", signature)


def generate_app_jwt(app_id: str, private_key: str) -> str:
    """Generate a GitHub App JWT signed with RS256.

    The JWT is valid for 10 minutes (GitHub maximum is 10 minutes).
    We back-date ``iat`` by 60 s to absorb minor clock-skew between
    the local machine and GitHub's servers.

    Args:
        app_id:      GitHub App numeric ID (as string).
        private_key: PEM-encoded RSA private key, with real newlines.

    Returns:
        A signed JWT string ready for ``Authorization: Bearer`` usage.
    """
    now = int(time.time())
    payload = {
        "iat": now - 60,   # issued-at (60 s in the past to handle clock skew)
        "exp": now + 600,  # expires in 10 minutes
        "iss": app_id,
    }
    token = jwt.encode(payload, private_key, algorithm="RS256")
    # PyJWT >= 2.x always returns str, but handle bytes for older builds
    if isinstance(token, bytes):
        return token.decode("utf-8")
    return token
