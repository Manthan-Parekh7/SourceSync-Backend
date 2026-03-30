"""Tests for the webhook signature verification utility."""
from __future__ import annotations

import hashlib
import hmac

from app.utils.signature_verifier import verify_github_signature

SECRET = "test-secret"
PAYLOAD = b'{"action": "opened"}'


def _make_signature(payload: bytes, secret: str) -> str:
    digest = hmac.new(
        key=secret.encode("utf-8"),
        msg=payload,
        digestmod=hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


class TestVerifyGitHubSignature:

    def test_valid_signature(self) -> None:
        sig = _make_signature(PAYLOAD, SECRET)
        assert verify_github_signature(
            payload=PAYLOAD, secret=SECRET, signature_header=sig
        ) is True

    def test_invalid_signature(self) -> None:
        assert verify_github_signature(
            payload=PAYLOAD, secret=SECRET, signature_header="sha256=bad"
        ) is False

    def test_missing_prefix(self) -> None:
        assert verify_github_signature(
            payload=PAYLOAD, secret=SECRET, signature_header="nope"
        ) is False

    def test_empty_header(self) -> None:
        assert verify_github_signature(
            payload=PAYLOAD, secret=SECRET, signature_header=""
        ) is False
