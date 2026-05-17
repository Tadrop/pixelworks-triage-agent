"""HMAC signature verification for the contact-form webhook."""

from __future__ import annotations

import hashlib
import hmac
import os

from src.intake import verify_webhook_signature


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_valid_signature_accepted():
    body = b'{"message": "hi"}'
    sig = _sign(body, os.environ.get("WEBHOOK_SHARED_SECRET", "change-me"))
    assert verify_webhook_signature(body, sig) is True


def test_invalid_signature_rejected():
    assert verify_webhook_signature(b'{"x": 1}', "sha256=deadbeef") is False


def test_missing_signature_rejected():
    assert verify_webhook_signature(b"x", None) is False
