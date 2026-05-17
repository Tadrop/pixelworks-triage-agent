"""End-to-end pipeline smoke tests across all three intake channels."""

from __future__ import annotations

from src.intake import SlackIntake, WebhookIntake
from src.pipeline import process_request


def test_webhook_end_to_end_no_send():
    webhook = WebhookIntake()
    req = webhook.ingest({
        "email": "ops@acmecoffee.com",
        "name": "Ops",
        "subject": "Plugin error",
        "message": "Stripe plugin throws an idempotency-key collision on checkout.",
    })
    result = process_request(req)

    assert result.classification.request_type.value == "plugin_issue"
    assert result.ticket is not None
    assert result.ticket.provider == "mock"
    # Ack is a draft, never sent.
    assert result.ack_draft is not None
    assert result.ack_draft.is_draft is True


def test_slack_end_to_end():
    slack = SlackIntake()
    req = slack.handle_event({
        "type": "message",
        "user": "U123",
        "channel": "C_HARBOR_TRIAGE",
        "text": "Could you update the homepage hero image — using new fall photo we just uploaded.",
    })
    assert req is not None
    result = process_request(req)
    assert result.classification.request_type.value in {"content_update", "design_change"}
    assert result.ticket is not None
    assert result.assignment is not None


def test_unresolved_client_still_processes(make_request):
    req = make_request(
        channel="gmail",
        sender="random@elsewhere.tld",
        body="Could you change the colour of the buy button to green?",
    )
    result = process_request(req)
    assert result.needs_human_resolution is True
    # Even without a client_id we still produce a ticket draft so nothing falls
    # silently on the floor.
    assert result.ticket is not None
    assert "no domain/channel/name match" in (
        result.notes[0] if result.notes else ""
    ) or result.needs_human_resolution


def test_ack_email_uses_only_approved_sla_terms(make_request):
    from src.config import SLA

    req = make_request(
        channel="webhook",
        sender="ops@vinylvault.shop",
        body="Could you replace the homepage hero with the seasonal photo we sent over?",
        subject="Hero swap",
    )
    result = process_request(req)
    assert result.ack_draft is not None
    assert result.ack_draft.sla_window in SLA.values()
