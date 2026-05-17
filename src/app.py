"""FastAPI server — webhook intake + Slack events + health check.

This is the long-running production entry point. For one-shot CLI demos use
``main.py`` instead.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Header, HTTPException, Request

from src.config import settings
from src.intake import SlackIntake, WebhookIntake, verify_webhook_signature
from src.logging_setup import configure_logging
from src.models import TriageResult
from src.pipeline import process_request

configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="PixelWorks Triage Agent", version="0.1.0")
_slack = SlackIntake()
_webhook = WebhookIntake()


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "mock_mode": settings().mock_mode}


@app.post("/intake/webhook")
async def intake_webhook(request: Request, x_signature: str | None = Header(default=None)) -> dict:
    raw = await request.body()
    if not verify_webhook_signature(raw, x_signature):
        raise HTTPException(status_code=401, detail="invalid signature")
    payload = await request.json()
    req = _webhook.ingest(payload)
    result: TriageResult = process_request(req)
    return result.model_dump(mode="json")


@app.post("/intake/slack")
async def intake_slack(request: Request) -> dict:
    payload = await request.json()
    # Slack URL-verification handshake.
    if payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge", "")}

    event = payload.get("event") or {}
    req = _slack.handle_event(event)
    if req is None:
        return {"status": "ignored"}
    result = process_request(req)
    return result.model_dump(mode="json")
