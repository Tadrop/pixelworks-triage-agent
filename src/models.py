"""Pydantic schemas shared across the pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Channel = Literal["gmail", "slack", "webhook"]


class RequestType(str, Enum):
    CONTENT_UPDATE = "content_update"
    BUG_FIX = "bug_fix"
    DESIGN_CHANGE = "design_change"
    PLUGIN_ISSUE = "plugin_issue"
    URGENT_OUTAGE = "urgent_outage"


class Urgency(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    EMERGENCY = "emergency"


class IncomingRequest(BaseModel):
    """Normalised request as it enters the pipeline."""

    id: str
    channel: Channel
    sender: str  # email address, slack user id, or form-submitter id
    subject: str | None = None
    body: str
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    raw_metadata: dict = Field(default_factory=dict)


class IdentifiedRequest(BaseModel):
    """Request with a resolved client_id (or flagged for human review)."""

    request: IncomingRequest
    client_id: str | None
    client_name: str | None
    needs_human_resolution: bool = False
    resolution_notes: str | None = None


class Classification(BaseModel):
    request_type: RequestType
    urgency: Urgency
    is_ambiguous: bool = False
    clarifying_questions: list[str] = Field(default_factory=list)
    extracted_problem_description: str

    @field_validator("clarifying_questions")
    @classmethod
    def _clarifications_when_ambiguous(cls, v: list[str], info) -> list[str]:
        if info.data.get("is_ambiguous") and not v:
            raise ValueError("clarifying_questions required when is_ambiguous=True")
        return v


class CitedTicket(BaseModel):
    ticket_id: str
    summary: str
    hours: float
    similarity: float


class Estimate(BaseModel):
    hours: float = Field(gt=0)
    cited_tickets: list[CitedTicket] = Field(min_length=2)
    reasoning: str
    cold_start: bool = False

    @field_validator("cited_tickets")
    @classmethod
    def _min_two_citations(cls, v: list[CitedTicket]) -> list[CitedTicket]:
        if len(v) < 2:
            raise ValueError("Estimate must cite at least 2 past tickets")
        return v


class ColdStartEstimate(BaseModel):
    """Issued when RAG has no comparable tickets — never invent hours."""

    message: str = "No comparable history — manual estimate required."
    cold_start: bool = True


class DeveloperAssignment(BaseModel):
    developer_id: str
    developer_name: str
    rationale: str


class TicketDraft(BaseModel):
    title: str
    description: str
    client_id: str | None
    request_type: RequestType
    urgency: Urgency
    estimated_hours: float | None
    assignee_id: str | None
    cited_ticket_ids: list[str] = Field(default_factory=list)


class TicketRef(BaseModel):
    """Confirmation returned after creating the ticket in ClickUp/Trello."""

    provider: str
    external_id: str
    url: str | None = None


class AckEmailDraft(BaseModel):
    """Drafted-only — never auto-sent."""

    to: str
    subject: str
    body: str
    sla_window: str
    is_draft: bool = True


class TriageResult(BaseModel):
    """Final pipeline output for a single request."""

    request_id: str
    client_id: str | None
    classification: Classification | None
    estimate: Estimate | ColdStartEstimate | None
    assignment: DeveloperAssignment | None
    ticket: TicketRef | None
    ack_draft: AckEmailDraft | None
    clarifying_email_draft: AckEmailDraft | None = None
    emergency_alert_dispatched: bool = False
    needs_human_resolution: bool = False
    notes: list[str] = Field(default_factory=list)
