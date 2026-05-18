"""Outputs: ticket draft assembly + provider dispatch."""

from __future__ import annotations

import pytest

from src.identifier import identify_client
from src.models import (
    AckEmailDraft,
    CitedTicket,
    Classification,
    ColdStartEstimate,
    Estimate,
    RequestType,
    Urgency,
)
from src.outputs import draft_ack_email, draft_clarifying_email
from src.outputs.ticket import (
    TicketCreationError,
    build_ticket_draft,
    create_ticket,
)


def _classification(**overrides) -> Classification:
    base = {
        "request_type": RequestType.CONTENT_UPDATE,
        "urgency": Urgency.LOW,
        "is_ambiguous": False,
        "extracted_problem_description": "update hours on contact page",
    }
    base.update(overrides)
    return Classification(**base)


def _estimate() -> Estimate:
    return Estimate(
        hours=1.5,
        cited_tickets=[
            CitedTicket(ticket_id="T-0001", summary="a", hours=1.0, similarity=0.7),
            CitedTicket(ticket_id="T-0002", summary="b", hours=2.0, similarity=0.6),
        ],
        reasoning="median of two close hits",
    )


def test_build_ticket_draft_includes_citations(make_request):
    req = make_request(channel="gmail", sender="owner@acmecoffee.com")
    identified = identify_client(req)
    draft = build_ticket_draft(identified, _classification(), _estimate(), None)
    assert "T-0001" in draft.description
    assert "T-0002" in draft.description
    assert draft.estimated_hours == 1.5
    assert "[LOW]" in draft.title


def test_build_ticket_draft_marks_cold_start(make_request):
    req = make_request(channel="gmail", sender="owner@acmecoffee.com")
    identified = identify_client(req)
    draft = build_ticket_draft(identified, _classification(), ColdStartEstimate(), None)
    assert "COLD START" in draft.description
    assert draft.estimated_hours is None


def test_create_ticket_mock_provider_returns_ref():
    draft = build_ticket_draft.__wrapped__ if hasattr(build_ticket_draft, "__wrapped__") else None
    _ = draft  # silence
    # Construct a minimal draft directly
    from src.models import TicketDraft
    td = TicketDraft(
        title="t",
        description="d",
        client_id="c_x",
        request_type=RequestType.CONTENT_UPDATE,
        urgency=Urgency.LOW,
        estimated_hours=1.0,
        assignee_id=None,
        cited_ticket_ids=[],
    )
    ref = create_ticket(td)
    assert ref.provider == "mock"
    assert ref.external_id.startswith("MOCK-")


def test_create_ticket_unknown_provider(monkeypatch):
    from src.config import settings
    monkeypatch.setenv("TICKET_PROVIDER", "fakeprovider")
    settings.cache_clear()
    try:
        from src.models import TicketDraft
        td = TicketDraft(
            title="t",
            description="d",
            client_id="c_x",
            request_type=RequestType.CONTENT_UPDATE,
            urgency=Urgency.LOW,
            estimated_hours=1.0,
            assignee_id=None,
            cited_ticket_ids=[],
        )
        with pytest.raises(TicketCreationError):
            create_ticket(td)
    finally:
        monkeypatch.setenv("TICKET_PROVIDER", "mock")
        settings.cache_clear()


def test_ack_email_with_cold_start(make_request):
    req = make_request(channel="gmail", sender="owner@acmecoffee.com")
    identified = identify_client(req)
    ack: AckEmailDraft = draft_ack_email(identified, _classification(), ColdStartEstimate())
    assert ack.is_draft is True
    assert "scope this against your retainer" in ack.body


def test_sla_helper_rejects_unknown_urgency():
    """No deadline phrasing outside the approved SLA dictionary."""

    from src.outputs.ack import _sla_for

    with pytest.raises(ValueError, match="Unknown urgency"):
        _sla_for("whenever-you-can")


def test_clarifying_email_requires_questions(make_request):
    req = make_request(channel="gmail", sender="owner@acmecoffee.com")
    identified = identify_client(req)
    cls = _classification()  # is_ambiguous=False
    with pytest.raises(ValueError):
        draft_clarifying_email(identified, cls)


def test_clickup_dispatch_requires_credentials(monkeypatch):
    from src.config import settings
    monkeypatch.setenv("TICKET_PROVIDER", "clickup")
    monkeypatch.setenv("CLICKUP_API_TOKEN", "")
    monkeypatch.setenv("CLICKUP_LIST_ID", "")
    settings.cache_clear()
    try:
        from src.models import TicketDraft
        td = TicketDraft(
            title="t",
            description="d",
            client_id="c_x",
            request_type=RequestType.BUG_FIX,
            urgency=Urgency.HIGH,
            estimated_hours=2.0,
            assignee_id=None,
            cited_ticket_ids=[],
        )
        with pytest.raises(TicketCreationError):
            create_ticket(td)
    finally:
        monkeypatch.setenv("TICKET_PROVIDER", "mock")
        settings.cache_clear()
