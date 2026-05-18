"""Logging helpers."""

from __future__ import annotations

import logging

from src.logging_setup import configure_logging, hash_sender, log_intake, safe_extra


def test_hash_sender_is_short_and_deterministic():
    a = hash_sender("user@example.com")
    b = hash_sender("user@example.com")
    assert a == b
    assert len(a) == 12
    assert hash_sender("other@example.com") != a


def test_safe_extra_redacts_body_fields():
    redacted = safe_extra({"body": "secret", "channel": "gmail", "html": "<p>x</p>"})
    assert redacted["body"] == "<redacted>"
    assert redacted["html"] == "<redacted>"
    assert redacted["channel"] == "gmail"


def test_log_intake_emits_record(caplog):
    logger = logging.getLogger("intake-test")
    with caplog.at_level(logging.INFO, logger="intake-test"):
        log_intake(logger, channel="gmail", sender="user@example.com", request_id="r1")
    assert any("sender_hash=" in r.message for r in caplog.records)
    # The raw email must not appear in any log record.
    assert not any("user@example.com" in r.message for r in caplog.records)


def test_configure_logging_runs():
    # Just verify no exception. Idempotent.
    configure_logging()
    configure_logging()
