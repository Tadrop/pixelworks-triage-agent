"""Edge cases for the intake adapters not covered by the e2e tests."""

from __future__ import annotations

import pytest

from src.intake import SlackIntake
from src.intake.gmail import GmailIntake
from src.intake.webhook import WebhookIntake


def test_gmail_mock_push_and_drain():
    g = GmailIntake()
    rid = g.push_mock(
        sender="ops@acmecoffee.com",
        subject="Hello",
        body="Please update the hours on our contact page.",
    )
    drained = list(g.fetch())
    assert len(drained) == 1
    assert drained[0].id == rid
    assert drained[0].channel == "gmail"
    # Drain is destructive.
    assert list(g.fetch()) == []


def test_gmail_real_path_raises_outside_mock(monkeypatch):
    """Outside mock mode we deliberately raise so prod misconfigs surface fast."""

    from src.config import Settings, settings
    settings.cache_clear()
    monkeypatch.setenv("MOCK_MODE", "false")
    # Re-construct via the cached accessor
    real = Settings()
    monkeypatch.setattr("src.intake.gmail.settings", lambda: real)
    try:
        g = GmailIntake()
        with pytest.raises(NotImplementedError):
            list(g.fetch())
    finally:
        settings.cache_clear()


def test_slack_ignores_bot_messages():
    s = SlackIntake()
    assert s.handle_event({"type": "message", "bot_id": "B1", "text": "echo"}) is None
    assert s.handle_event({"type": "message", "subtype": "channel_join", "text": "x"}) is None
    assert s.handle_event({"type": "reaction_added"}) is None
    assert s.handle_event({"type": "message", "user": "U1", "text": ""}) is None


def test_webhook_rejects_empty_message():
    w = WebhookIntake()
    with pytest.raises(ValueError):
        w.ingest({"email": "x@y.com", "subject": "hi"})


def test_webhook_fetch_drains():
    w = WebhookIntake()
    w.ingest({"email": "x@acmecoffee.com", "subject": "s", "message": "hello"})
    items = list(w.fetch())
    assert len(items) == 1
    assert list(w.fetch()) == []
