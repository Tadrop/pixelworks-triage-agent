"""Create the ticket in the agency's project tool.

Supported providers (via ``TICKET_PROVIDER`` env):
  - ``mock``    — no network call; useful for CI and local demos.
  - ``clickup`` — POST to ClickUp's REST API.
  - ``trello``  — POST to Trello's REST API.
"""

from __future__ import annotations

import logging
import uuid

import requests

from src.config import settings
from src.models import (
    ColdStartEstimate,
    DeveloperAssignment,
    Estimate,
    IdentifiedRequest,
    TicketDraft,
    TicketRef,
)

logger = logging.getLogger(__name__)


class TicketCreationError(RuntimeError):
    pass


def build_ticket_draft(
    identified: IdentifiedRequest,
    classification,
    estimate: Estimate | ColdStartEstimate | None,
    assignment: DeveloperAssignment | None,
) -> TicketDraft:
    req = identified.request

    if isinstance(estimate, Estimate):
        hours = estimate.hours
        cited_ids = [c.ticket_id for c in estimate.cited_tickets]
        estimate_block = (
            f"Estimated effort: {hours}h\n"
            f"Cited past tickets: {', '.join(cited_ids)}\n"
            f"Reasoning: {estimate.reasoning}\n"
        )
    else:
        hours = None
        cited_ids = []
        estimate_block = "Estimated effort: COLD START — no comparable history. Manual estimate required.\n"

    description = (
        f"**Client:** {identified.client_name or 'UNRESOLVED'}  \n"
        f"**Channel:** {req.channel}  \n"
        f"**Type:** {classification.request_type.value}  \n"
        f"**Urgency:** {classification.urgency.value}  \n\n"
        f"**Problem:**  \n{classification.extracted_problem_description}\n\n"
        f"{estimate_block}\n"
        f"**Routing:** {assignment.developer_name if assignment else 'unassigned'} "
        f"({assignment.rationale if assignment else 'n/a'})\n\n"
        f"---\n**Original message:**\n{req.body}\n"
    )

    return TicketDraft(
        title=f"[{classification.urgency.value.upper()}] {req.subject or classification.extracted_problem_description[:80]}",
        description=description,
        client_id=identified.client_id,
        request_type=classification.request_type,
        urgency=classification.urgency,
        estimated_hours=hours,
        assignee_id=assignment.developer_id if assignment else None,
        cited_ticket_ids=cited_ids,
    )


def create_ticket(draft: TicketDraft) -> TicketRef:
    provider = settings().ticket_provider.lower()
    if provider == "mock":
        return _create_mock(draft)
    if provider == "clickup":
        return _create_clickup(draft)
    if provider == "trello":
        return _create_trello(draft)
    raise TicketCreationError(f"Unknown TICKET_PROVIDER={provider!r}")


def _create_mock(draft: TicketDraft) -> TicketRef:
    ext_id = f"MOCK-{uuid.uuid4().hex[:8].upper()}"
    logger.info("ticket.create provider=mock id=%s title=%s", ext_id, draft.title)
    return TicketRef(provider="mock", external_id=ext_id, url=None)


def _create_clickup(draft: TicketDraft) -> TicketRef:
    token = settings().clickup_token
    list_id = settings().clickup_list_id
    if not (token and list_id):
        raise TicketCreationError("CLICKUP_API_TOKEN and CLICKUP_LIST_ID required")
    url = f"https://api.clickup.com/api/v2/list/{list_id}/task"
    try:
        resp = requests.post(
            url,
            headers={"Authorization": token, "Content-Type": "application/json"},
            json={
                "name": draft.title,
                "description": draft.description,
                "priority": _clickup_priority(draft.urgency.value),
                "assignees": [draft.assignee_id] if draft.assignee_id else [],
                "tags": [draft.request_type.value],
            },
            timeout=15,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("clickup.create failed")
        raise TicketCreationError(f"ClickUp API error: {exc}") from exc

    data = resp.json()
    return TicketRef(provider="clickup", external_id=data["id"], url=data.get("url"))


def _clickup_priority(urgency: str) -> int:
    return {"emergency": 1, "high": 2, "medium": 3, "low": 4}.get(urgency, 3)


def _create_trello(draft: TicketDraft) -> TicketRef:
    from src.config import settings as _s
    key = (_s().__dict__.get("trello_api_key")) or ""  # type: ignore[attr-defined]
    token = (_s().__dict__.get("trello_api_token")) or ""  # type: ignore[attr-defined]
    list_id = (_s().__dict__.get("trello_list_id")) or ""  # type: ignore[attr-defined]
    if not (key and token and list_id):
        raise TicketCreationError("TRELLO_API_KEY/TOKEN/LIST_ID required")
    try:
        resp = requests.post(
            "https://api.trello.com/1/cards",
            params={"key": key, "token": token, "idList": list_id},
            json={"name": draft.title, "desc": draft.description},
            timeout=15,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("trello.create failed")
        raise TicketCreationError(f"Trello API error: {exc}") from exc
    data = resp.json()
    return TicketRef(provider="trello", external_id=data["id"], url=data.get("url"))
