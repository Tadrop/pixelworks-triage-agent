"""End-to-end triage pipeline orchestrator.

Single public entry: :func:`process_request`. Each step is a small, swappable
unit and the function is deliberately linear so it reads top-to-bottom like the
architecture diagram in CLAUDE.md.
"""

from __future__ import annotations

import logging

from src.classifier import classify
from src.emergency import get_alerter
from src.estimator import estimate_effort
from src.identifier import identify_client
from src.models import (
    AckEmailDraft,
    ColdStartEstimate,
    Estimate,
    IncomingRequest,
    TriageResult,
    Urgency,
)
from src.outputs import create_ticket, draft_ack_email, draft_clarifying_email
from src.outputs.ticket import build_ticket_draft
from src.router import route_to_developer

logger = logging.getLogger(__name__)


def process_request(request: IncomingRequest) -> TriageResult:
    """Run a single request through every stage of the triage pipeline."""

    notes: list[str] = []

    # 1) Identify client
    identified = identify_client(request)
    if identified.needs_human_resolution:
        notes.append("client could not be auto-identified — flagged for human review")

    # 2) Classify
    classification = classify(request)
    logger.info(
        "pipeline.classified request_id=%s type=%s urgency=%s ambiguous=%s",
        request.id,
        classification.request_type.value,
        classification.urgency.value,
        classification.is_ambiguous,
    )

    # 3) Emergency fast path — fire alert BEFORE doing RAG/routing work
    emergency_fired = False
    if classification.urgency == Urgency.EMERGENCY:
        get_alerter().enqueue_emergency(
            request_id=request.id,
            client_name=identified.client_name,
            summary=classification.extracted_problem_description,
        )
        emergency_fired = True
        notes.append("emergency Slack alert dispatched via fast path")

    # 4) Ambiguous request → clarifying email, no estimate / routing yet
    if classification.is_ambiguous:
        clarifying = draft_clarifying_email(identified, classification)
        return TriageResult(
            request_id=request.id,
            client_id=identified.client_id,
            classification=classification,
            estimate=None,
            assignment=None,
            ticket=None,
            ack_draft=None,
            clarifying_email_draft=clarifying,
            emergency_alert_dispatched=emergency_fired,
            needs_human_resolution=identified.needs_human_resolution,
            notes=notes,
        )

    # 5) Estimate (RAG-grounded)
    estimate: Estimate | ColdStartEstimate | None
    estimate = estimate_effort(request, classification)
    if isinstance(estimate, ColdStartEstimate):
        notes.append("no comparable history — manual estimate required")

    # 6) Route to developer (only when we have a real estimate)
    assignment = None
    if isinstance(estimate, Estimate):
        assignment = route_to_developer(classification, estimate)

    # 7) Create the ticket
    draft = build_ticket_draft(identified, classification, estimate, assignment)
    ticket_ref = create_ticket(draft)

    # 8) Draft (never send) the client acknowledgement
    ack: AckEmailDraft = draft_ack_email(identified, classification, estimate)

    return TriageResult(
        request_id=request.id,
        client_id=identified.client_id,
        classification=classification,
        estimate=estimate,
        assignment=assignment,
        ticket=ticket_ref,
        ack_draft=ack,
        emergency_alert_dispatched=emergency_fired,
        needs_human_resolution=identified.needs_human_resolution,
        notes=notes,
    )
