"""FastAPI server endpoints."""

from __future__ import annotations

import hashlib
import hmac
import json
import os

import pytest
from fastapi.testclient import TestClient

from src.app import app

WEBHOOK_SECRET = os.environ.get("WEBHOOK_SHARED_SECRET", "change-me")


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


def test_healthz(client: TestClient):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["mock_mode"] is True


def test_webhook_intake_signed(client: TestClient):
    payload = {
        "email": "ops@acmecoffee.com",
        "name": "Ops",
        "subject": "Hours update",
        "message": "Please update the hours on our contact page to 8-6 Mon-Fri.",
    }
    raw = json.dumps(payload).encode()
    resp = client.post(
        "/intake/webhook",
        content=raw,
        headers={"X-Signature": _sign(raw), "content-type": "application/json"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ack_draft"]["is_draft"] is True
    assert body["ticket"]["provider"] == "mock"


def test_webhook_rejects_bad_signature(client: TestClient):
    resp = client.post(
        "/intake/webhook",
        json={"message": "hi"},
        headers={"X-Signature": "sha256=deadbeef"},
    )
    assert resp.status_code == 401


def test_slack_url_verification(client: TestClient):
    resp = client.post("/intake/slack", json={"type": "url_verification", "challenge": "abc123"})
    assert resp.status_code == 200
    assert resp.json() == {"challenge": "abc123"}


def test_slack_event_ignored_when_no_text(client: TestClient):
    resp = client.post(
        "/intake/slack",
        json={"event": {"type": "message", "user": "U1", "channel": "C_ACME_TRIAGE", "text": ""}},
    )
    assert resp.json() == {"status": "ignored"}


def test_slack_event_processed(client: TestClient):
    resp = client.post(
        "/intake/slack",
        json={
            "event": {
                "type": "message",
                "user": "U1",
                "channel": "C_ACME_TRIAGE",
                "text": "Could you change the primary button colour on the homepage to teal?",
            }
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticket"] is not None
    assert body["ack_draft"]["is_draft"] is True
