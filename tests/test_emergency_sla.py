"""Required SLA tests for the emergency fast path.

Two angles:
  1. Dispatch latency stays well under the 60s budget.
  2. Emergency events jump non-emergency events already queued.
"""

from __future__ import annotations

import threading
import time

import pytest

from src.emergency import EmergencyAlerter, get_alerter
from src.models import IncomingRequest
from src.pipeline import process_request


def test_emergency_alert_dispatched_within_sla():
    captured: list[tuple[str, str]] = []
    sender_lock = threading.Lock()

    def fake_sender(channel: str, text: str) -> None:
        with sender_lock:
            captured.append((channel, text))

    alerter = EmergencyAlerter(sender=fake_sender)
    alerter.start()
    try:
        event = alerter.enqueue_emergency(
            request_id="r_test",
            client_name="Acme",
            summary="site is down — 500 errors sitewide",
        )
        # Wait at most 2s — the 60s budget is generous; in practice it's milliseconds.
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if alerter.dispatched_latencies():
                break
            time.sleep(0.01)

        assert captured, "Slack sender was never called"
        latencies = alerter.dispatched_latencies()
        assert latencies, "alerter recorded no dispatch"
        _, latency_s = latencies[0]
        assert latency_s < 60.0, f"emergency dispatch took {latency_s:.3f}s — over SLA"
        assert latency_s < 1.0, f"in-memory dispatch should be sub-second (got {latency_s:.3f}s)"
        assert ":rotating_light:" in captured[0][1]
        _ = event
    finally:
        alerter.stop()


def test_emergency_jumps_ahead_of_batched_events():
    """An emergency queued AFTER lower-priority events must dispatch first."""

    order: list[str] = []
    cond = threading.Condition()

    def fake_sender(channel: str, text: str) -> None:
        with cond:
            order.append(text)
            cond.notify_all()

    alerter = EmergencyAlerter(sender=fake_sender)
    alerter.start()
    try:
        from src.emergency.alerter import DEFAULT_PRIORITY, EmergencyEvent

        # Fill the queue with low-priority items first.
        for i in range(5):
            alerter._queue.put(EmergencyEvent(
                priority=DEFAULT_PRIORITY,
                enqueued_at=time.monotonic(),
                request_id=f"low_{i}",
                client_name="X",
                summary="routine",
                channel="#triage",
            ))
        # Then an emergency.
        alerter.enqueue_emergency(
            request_id="boom",
            client_name="Acme",
            summary="emergency",
        )

        with cond:
            cond.wait_for(lambda: len(order) >= 6, timeout=2.0)

        assert ":rotating_light:" in order[0], (
            f"emergency should have been dispatched first; got order={order}"
        )
    finally:
        alerter.stop()


def test_emergency_dispatched_end_to_end_via_pipeline(make_request):
    """An emergency-classified request must enqueue on the alerter."""

    alerter = get_alerter()

    req: IncomingRequest = make_request(
        channel="gmail",
        sender="owner@vinylvault.shop",
        subject="Site down",
        body="Our site is down — 500 error sitewide. Customers can't checkout. Emergency.",
    )
    result = process_request(req)
    assert result.emergency_alert_dispatched, "pipeline should mark emergency dispatched"

    # Wait briefly for the worker thread to confirm
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        latencies = alerter.dispatched_latencies()
        if latencies:
            assert latencies[-1][1] < 60.0
            return
        time.sleep(0.01)

    pytest.fail("alerter never logged a dispatch within 2s")
