"""Shared test fixtures.

Every test runs in MOCK_MODE so we never need real API credentials in CI.
The emergency alerter is reset between tests so latency measurements aren't
contaminated by prior runs.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("MOCK_MODE", "true")
os.environ.setdefault("TICKET_PROVIDER", "mock")


@pytest.fixture(autouse=True)
def _reset_alerter():
    """Make sure each test gets a fresh emergency queue."""

    from src.emergency import reset_alerter
    reset_alerter()
    yield
    reset_alerter()


@pytest.fixture
def make_request():
    from src.intake.base import new_request_id
    from src.models import IncomingRequest

    def _make(*, channel="webhook", sender="user@acmecoffee.com", subject="x", body="x", meta=None):
        return IncomingRequest(
            id=new_request_id("tst"),
            channel=channel,
            sender=sender,
            subject=subject,
            body=body,
            raw_metadata=meta or {},
        )

    return _make
