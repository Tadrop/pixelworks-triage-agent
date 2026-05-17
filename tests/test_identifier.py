"""Client identifier resolution rules."""

from __future__ import annotations

from src.identifier import identify_client


def test_identifies_client_by_email_domain(make_request):
    req = make_request(channel="gmail", sender="owner@acmecoffee.com")
    result = identify_client(req)
    assert result.client_id == "c_acme"
    assert result.needs_human_resolution is False


def test_identifies_client_by_slack_channel(make_request):
    req = make_request(
        channel="slack",
        sender="U123",
        meta={"channel_id": "C_BLUE_TRIAGE"},
    )
    result = identify_client(req)
    assert result.client_id == "c_blue"


def test_identifies_client_by_name_in_body(make_request):
    req = make_request(
        channel="webhook",
        sender="form-submitter",
        body="Hello, this is on the Ridgeline Outdoors site — the menu is broken.",
    )
    result = identify_client(req)
    assert result.client_id == "c_ridge"


def test_unknown_sender_flagged_for_human(make_request):
    req = make_request(channel="gmail", sender="random@unknown-domain.tld", body="hi")
    result = identify_client(req)
    assert result.needs_human_resolution is True
    assert result.client_id is None
