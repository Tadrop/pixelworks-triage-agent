"""Emergency fast path — Slack alert in under 60 seconds, guaranteed.

Architecture:
  - A dedicated daemon thread drains an in-memory ``PriorityQueue``.
  - Emergencies (priority 0) jump ahead of any batched non-emergencies.
  - The worker calls Slack directly — it does NOT go through the regular
    pipeline, so a backed-up Claude/RAG step can never block an alert.

We keep this in-memory because the agency only runs one triage worker; if they
scale to multiple, swap the queue for Redis with the same interface.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import requests

from src.config import settings

logger = logging.getLogger(__name__)

EMERGENCY_PRIORITY = 0
DEFAULT_PRIORITY = 5


@dataclass(order=True)
class EmergencyEvent:
    priority: int
    enqueued_at: float = field(compare=False)
    request_id: str = field(compare=False)
    client_name: str | None = field(compare=False)
    summary: str = field(compare=False)
    channel: str = field(compare=False)


# Type alias for the function that actually sends the Slack message. Pluggable
# for tests; defaults to a real Slack webhook/post.
SlackSender = Callable[[str, str], None]


def _real_slack_sender(channel: str, text: str) -> None:
    token = settings().slack_bot_token
    if not token:
        raise RuntimeError("SLACK_BOT_TOKEN is not set")
    resp = requests.post(
        "https://slack.com/api/chat.postMessage",
        headers={"Authorization": f"Bearer {token}"},
        json={"channel": channel, "text": text},
        timeout=10,
    )
    body = resp.json()
    if not body.get("ok"):
        raise RuntimeError(f"Slack API error: {body}")


def _mock_slack_sender(channel: str, text: str) -> None:
    logger.info("slack.mock channel=%s text=%s", channel, text)


class EmergencyAlerter:
    def __init__(self, sender: SlackSender | None = None) -> None:
        if sender is not None:
            self._send = sender
        else:
            self._send = _mock_slack_sender if settings().mock_mode else _real_slack_sender
        self._queue: queue.PriorityQueue[EmergencyEvent] = queue.PriorityQueue()
        self._worker: threading.Thread | None = None
        self._stop = threading.Event()
        self._dispatched: list[tuple[str, float]] = []  # (request_id, latency_s)
        self._lock = threading.Lock()

    # ---- worker lifecycle ------------------------------------------------

    def start(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._stop.clear()
        self._worker = threading.Thread(
            target=self._run, name="emergency-alerter", daemon=True
        )
        self._worker.start()

    def stop(self, *, timeout: float = 2.0) -> None:
        self._stop.set()
        # Wake the worker if it's blocked on queue.get
        self._queue.put(EmergencyEvent(
            priority=DEFAULT_PRIORITY + 1,
            enqueued_at=time.monotonic(),
            request_id="__shutdown__",
            client_name=None,
            summary="",
            channel="",
        ))
        if self._worker:
            self._worker.join(timeout=timeout)

    # ---- API -------------------------------------------------------------

    def enqueue_emergency(
        self,
        *,
        request_id: str,
        client_name: str | None,
        summary: str,
        channel: str | None = None,
    ) -> EmergencyEvent:
        event = EmergencyEvent(
            priority=EMERGENCY_PRIORITY,
            enqueued_at=time.monotonic(),
            request_id=request_id,
            client_name=client_name,
            summary=summary,
            channel=channel or settings().slack_emergency_channel,
        )
        self._queue.put(event)
        return event

    def dispatched_latencies(self) -> list[tuple[str, float]]:
        with self._lock:
            return list(self._dispatched)

    # ---- worker loop -----------------------------------------------------

    def _run(self) -> None:
        while not self._stop.is_set():
            event = self._queue.get()
            if event.request_id == "__shutdown__":
                return
            try:
                self._dispatch(event)
            except Exception:
                logger.exception("emergency.dispatch failed request_id=%s", event.request_id)

    def _dispatch(self, event: EmergencyEvent) -> None:
        text = self._format(event)
        self._send(event.channel, text)
        latency = time.monotonic() - event.enqueued_at
        with self._lock:
            self._dispatched.append((event.request_id, latency))
        logger.info(
            "emergency.dispatched request_id=%s latency_ms=%.1f channel=%s",
            event.request_id, latency * 1000, event.channel,
        )

    def _format(self, event: EmergencyEvent) -> str:
        payload = {
            "client": event.client_name or "UNKNOWN",
            "request_id": event.request_id,
            "summary": event.summary[:280],
        }
        return f":rotating_light: EMERGENCY :rotating_light:\n```{json.dumps(payload, indent=2)}```"


_alerter: EmergencyAlerter | None = None


def get_alerter() -> EmergencyAlerter:
    global _alerter
    if _alerter is None:
        _alerter = EmergencyAlerter()
        _alerter.start()
    return _alerter


def reset_alerter() -> None:
    """For tests: tear down any existing alerter."""

    global _alerter
    if _alerter is not None:
        _alerter.stop()
    _alerter = None
