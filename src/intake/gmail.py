"""Gmail intake adapter.

In MOCK_MODE we serve from an in-memory queue so the rest of the pipeline can be
exercised end-to-end without OAuth. Outside mock mode this is where the Gmail
API client and `users.messages.list` polling would live.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable

from src.config import settings
from src.intake.base import IntakeAdapter, new_request_id
from src.logging_setup import log_intake
from src.models import IncomingRequest

logger = logging.getLogger(__name__)


class GmailIntake(IntakeAdapter):
    channel = "gmail"

    def __init__(self) -> None:
        self._mock_queue: list[dict] = []

    def push_mock(self, sender: str, subject: str, body: str) -> str:
        """Enqueue a fake inbound email for tests/demos."""

        req_id = new_request_id("eml")
        self._mock_queue.append({
            "id": req_id,
            "sender": sender,
            "subject": subject,
            "body": body,
        })
        return req_id

    def fetch(self) -> Iterable[IncomingRequest]:
        if settings().mock_mode:
            yield from self._drain_mock()
            return

        # Real path placeholder — actual Gmail API integration would go here.
        # We deliberately raise so prod misconfigs surface immediately rather
        # than silently dropping inbound mail.
        raise NotImplementedError(
            "Gmail OAuth path not configured. Set MOCK_MODE=true for local dev "
            "or implement Gmail API client to enable production polling."
        )

    def _drain_mock(self) -> Iterable[IncomingRequest]:
        while self._mock_queue:
            item = self._mock_queue.pop(0)
            req = IncomingRequest(
                id=item["id"],
                channel="gmail",
                sender=item["sender"],
                subject=item["subject"],
                body=item["body"],
            )
            log_intake(logger, channel=self.channel, sender=req.sender, request_id=req.id)
            yield req
