"""Contact-form webhook intake.

HMAC-signed payloads are verified against ``WEBHOOK_SHARED_SECRET`` before the
request is normalised. The form publisher must POST::

    {"email": "...", "name": "...", "subject": "...", "message": "..."}

and include header ``X-Signature: sha256=<hex>`` over the raw body.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from collections.abc import Iterable

from src.config import settings
from src.intake.base import IntakeAdapter, new_request_id
from src.logging_setup import log_intake
from src.models import IncomingRequest

logger = logging.getLogger(__name__)


def verify_webhook_signature(raw_body: bytes, signature_header: str | None) -> bool:
    if not signature_header:
        return False
    expected = hmac.new(
        settings().webhook_shared_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    provided = signature_header.removeprefix("sha256=").strip()
    return hmac.compare_digest(expected, provided)


class WebhookIntake(IntakeAdapter):
    channel = "webhook"

    def __init__(self) -> None:
        self._buffer: list[IncomingRequest] = []

    def ingest(self, payload: dict) -> IncomingRequest:
        sender = payload.get("email") or payload.get("name") or "anonymous"
        subject = payload.get("subject") or "Contact form submission"
        body = payload.get("message", "")
        if not body:
            raise ValueError("Webhook payload missing 'message' field")

        req = IncomingRequest(
            id=new_request_id("web"),
            channel="webhook",
            sender=sender,
            subject=subject,
            body=body,
            raw_metadata={"submitter_name": payload.get("name")},
        )
        log_intake(logger, channel=self.channel, sender=req.sender, request_id=req.id)
        self._buffer.append(req)
        return req

    def fetch(self) -> Iterable[IncomingRequest]:
        while self._buffer:
            yield self._buffer.pop(0)
