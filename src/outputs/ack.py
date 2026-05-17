"""Draft client-facing emails.

Two flavours:
  - :func:`draft_ack_email` — confirms receipt and gives an SLA window.
  - :func:`draft_clarifying_email` — asks targeted follow-up questions when
    the classifier flagged the request as ambiguous.

Both return :class:`AckEmailDraft` with ``is_draft=True``. **Nothing is ever
sent automatically** — drafts land in the agency's Gmail Drafts folder and a
human reviews before sending. The SLA window must come from ``config.SLA``;
no other deadline phrasing is allowed.
"""

from __future__ import annotations

from src.config import SLA
from src.models import (
    AckEmailDraft,
    Classification,
    ColdStartEstimate,
    Estimate,
    IdentifiedRequest,
)


def _sla_for(urgency: str) -> str:
    if urgency not in SLA:
        raise ValueError(f"Unknown urgency {urgency!r}; refusing to draft a deadline")
    return SLA[urgency]


def draft_ack_email(
    identified: IdentifiedRequest,
    classification: Classification,
    estimate: Estimate | ColdStartEstimate | None,
) -> AckEmailDraft:
    sla = _sla_for(classification.urgency.value)
    client = identified.client_name or "there"

    if isinstance(estimate, Estimate):
        scope = f"Our initial scoping puts this at roughly {estimate.hours:.1f} hours of work."
    else:
        scope = "We'll scope this against your retainer once we've taken a closer look."

    body = (
        f"Hi {client},\n\n"
        f"Thanks for reaching out — we've received your request "
        f"and it's now in our triage queue.\n\n"
        f"What we've got:\n"
        f"  • {classification.extracted_problem_description}\n\n"
        f"Next steps: a member of our team will be in touch {sla.lower()} "
        f"with confirmation and timing. {scope}\n\n"
        f"You don't need to do anything else right now.\n\n"
        f"— PixelWorks Support\n"
    )

    return AckEmailDraft(
        to=identified.request.sender,
        subject=f"Re: {identified.request.subject or 'your request'}",
        body=body,
        sla_window=sla,
        is_draft=True,
    )


def draft_clarifying_email(
    identified: IdentifiedRequest,
    classification: Classification,
) -> AckEmailDraft:
    if not classification.is_ambiguous or not classification.clarifying_questions:
        raise ValueError("draft_clarifying_email requires is_ambiguous=True with questions")

    client = identified.client_name or "there"
    questions = "\n".join(f"  • {q}" for q in classification.clarifying_questions)

    body = (
        f"Hi {client},\n\n"
        f"Thanks for getting in touch. To make sure we tackle the right thing "
        f"quickly, could you help us with a couple of quick questions?\n\n"
        f"{questions}\n\n"
        f"Once we have these details we'll get back to you with timing "
        f"under our standard SLA.\n\n"
        f"— PixelWorks Support\n"
    )

    return AckEmailDraft(
        to=identified.request.sender,
        subject=f"Re: {identified.request.subject or 'your request'} — quick clarifications",
        body=body,
        sla_window="pending clarification",
        is_draft=True,
    )
