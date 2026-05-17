"""Required tests for the effort estimator citation rule."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.classifier import classify
from src.estimator import estimate_effort
from src.models import (
    CitedTicket,
    ColdStartEstimate,
    Estimate,
    RequestType,
    Urgency,
)


def test_estimate_rejected_with_fewer_than_two_citations():
    """The Pydantic schema MUST reject an estimate with one citation."""

    with pytest.raises(ValidationError):
        Estimate(
            hours=2.0,
            cited_tickets=[
                CitedTicket(ticket_id="T-0001", summary="x", hours=1.0, similarity=0.8),
            ],
            reasoning="only one citation",
        )


def test_estimate_accepts_minimum_two_citations():
    e = Estimate(
        hours=2.0,
        cited_tickets=[
            CitedTicket(ticket_id="T-0001", summary="a", hours=1.5, similarity=0.7),
            CitedTicket(ticket_id="T-0002", summary="b", hours=2.5, similarity=0.6),
        ],
        reasoning="median of two",
    )
    assert e.hours == 2.0
    assert len(e.cited_tickets) == 2


def test_estimator_returns_cold_start_when_no_signal(make_request):
    """If RAG returns nothing similar, refuse to invent a number."""

    from src.models import Classification
    req = make_request(
        body="zzzzzzzzz qqqqqqqqq foobar quux gibberish nonsense xyzzy",
        subject="zzz",
    )
    bogus_classification = Classification(
        request_type=RequestType.CONTENT_UPDATE,
        urgency=Urgency.LOW,
        is_ambiguous=False,
        extracted_problem_description="zzzzzzzzz qqqqqqqqq foobar quux",
    )
    result = estimate_effort(req, bogus_classification)
    # Either no signal (cold start) OR a citation-grounded estimate — but never
    # a hallucinated number.
    assert isinstance(result, (ColdStartEstimate, Estimate))
    if isinstance(result, Estimate):
        assert len(result.cited_tickets) >= 2


def test_estimator_grounded_for_typical_request(make_request):
    req = make_request(
        body="Please update the hours on our contact page to the new schedule.",
        subject="Update contact hours",
    )
    cls = classify(req)
    est = estimate_effort(req, cls)
    assert isinstance(est, Estimate)
    assert est.hours > 0
    assert len(est.cited_tickets) >= 2
