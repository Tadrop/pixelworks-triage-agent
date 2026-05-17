"""Required test: vague requests draft clarifying questions, never guess."""

from __future__ import annotations

from src.pipeline import process_request


def test_vague_request_produces_clarifying_email(make_request):
    req = make_request(
        channel="gmail",
        sender="owner@blueharbor.co",
        subject="?",
        body="the site is broken",
    )
    result = process_request(req)

    assert result.classification.is_ambiguous is True
    assert result.clarifying_email_draft is not None
    assert result.clarifying_email_draft.is_draft is True
    # No estimate, no ticket, no assignment because we don't have enough info.
    assert result.estimate is None
    assert result.ticket is None
    assert result.assignment is None
    # And the clarifying email asks at least one specific question.
    assert len(result.classification.clarifying_questions) >= 1
    assert "?" in result.clarifying_email_draft.body


def test_specific_request_is_not_marked_ambiguous(make_request):
    req = make_request(
        channel="webhook",
        sender="ops@acmecoffee.com",
        body="Could you please change the primary button colour on the homepage to our brand teal #0E7C7B? Thanks.",
        subject="Homepage button colour",
    )
    result = process_request(req)
    assert result.classification.is_ambiguous is False
    assert result.clarifying_email_draft is None
    assert result.ack_draft is not None
    assert result.ack_draft.is_draft is True
