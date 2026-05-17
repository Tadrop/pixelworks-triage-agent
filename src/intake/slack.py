"""Slack intake adapter.

Slack events are normally pushed via the Events API; this adapter exposes a
single :meth:`handle_event` entry point that intake servers (FastAPI app) call
when a payload arrives. In mock mode the same method is used directly by tests.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable

from src.intake.base import IntakeAdapter, new_request_id
from src.logging_setup import log_intake
from src.models import IncomingRequest

logger = logging.getLogger(__name__)


class SlackIntake(IntakeAdapter):
    channel = "slack"

    def __init__(self) -> None:
        self._buffer: list[IncomingRequest] = []

    def handle_event(self, event: dict) -> IncomingRequest | None:
        """Normalise a Slack Events API payload into an IncomingRequest.

        Only ``message`` events with non-empty text and a non-bot author are
        forwarded; everything else is dropped to avoid feedback loops with the
        bot's own posts.
        """

        if event.get("type") != "message":
            return None
        if event.get("bot_id") or event.get("subtype"):
            return None
        text = (event.get("text") or "").strip()
        if not text:
            return None

        req = IncomingRequest(
            id=new_request_id("slk"),
            channel="slack",
            sender=event.get("user", "unknown"),
            subject=None,
            body=text,
            raw_metadata={"channel_id": event.get("channel")},
        )
        log_intake(logger, channel=self.channel, sender=req.sender, request_id=req.id)
        self._buffer.append(req)
        return req

    def fetch(self) -> Iterable[IncomingRequest]:
        while self._buffer:
            yield self._buffer.pop(0)
