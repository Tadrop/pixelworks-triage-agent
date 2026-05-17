"""Effort estimator.

Hard rules enforced here:
  - Every estimate MUST cite at least 2 retrieved past tickets.
  - If RAG returns fewer than 2 hits above the similarity floor, we return a
    :class:`ColdStartEstimate` rather than invent a number.

Both rules are also enforced at the Pydantic schema layer — this module is the
last line of defence before something with a fabricated number reaches a human.
"""

from __future__ import annotations

import logging
import statistics

from pydantic import ValidationError

from src.clients.claude import complete_json
from src.models import (
    CitedTicket,
    Classification,
    ColdStartEstimate,
    Estimate,
    IncomingRequest,
)
from src.rag import get_index
from src.rag.index import RAGHit

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You estimate developer effort for website-maintenance tickets.

You will be given:
- the new request
- 3–5 similar past tickets with their actual closed hours

Return a single JSON object:
{
  "hours": <float, must be grounded in the cited tickets>,
  "cited_tickets": [
    {"ticket_id": "...", "summary": "...", "hours": <float>, "similarity": <float>},
    ...
  ],
  "reasoning": "<one or two sentences referring to the cited tickets by id>"
}

Hard rules:
- cited_tickets MUST contain at least 2 entries, drawn ONLY from the provided list.
- Do NOT invent ticket ids, summaries, or hours.
- If the provided past tickets aren't actually similar, set hours to the median
  of the two closest and explain why in reasoning.
- Output JSON only.
"""


def _format_hits(hits: list[RAGHit]) -> str:
    lines = []
    for h in hits:
        lines.append(
            f"- id={h.ticket_id} similarity={h.similarity} hours={h.hours} "
            f"type={h.request_type} title={h.title!r} desc={h.description!r}"
        )
    return "\n".join(lines)


def _mock_estimate(hits: list[RAGHit]) -> dict:
    top = hits[:5]
    hours = round(statistics.median(h.hours for h in top), 2)
    return {
        "hours": hours,
        "cited_tickets": [
            {
                "ticket_id": h.ticket_id,
                "summary": h.title,
                "hours": h.hours,
                "similarity": h.similarity,
            }
            for h in top
        ],
        "reasoning": (
            f"Median of {len(top)} most-similar past tickets "
            f"({', '.join(h.ticket_id for h in top)}); "
            f"top similarity {top[0].similarity}."
        ),
    }


def estimate_effort(
    request: IncomingRequest,
    classification: Classification,
) -> Estimate | ColdStartEstimate:
    """Return a citation-grounded estimate or a ColdStartEstimate signal."""

    index = get_index()
    query = (
        f"{classification.extracted_problem_description}\n"
        f"{request.subject or ''}\n{request.body}"
    )
    hits = index.search(query, k=5, request_type=classification.request_type)

    if len(hits) < 2:
        logger.warning(
            "estimator.cold_start request_id=%s hits=%d", request.id, len(hits)
        )
        return ColdStartEstimate()

    user_prompt = (
        f"NEW REQUEST:\n"
        f"type={classification.request_type.value} "
        f"urgency={classification.urgency.value}\n"
        f"problem={classification.extracted_problem_description}\n\n"
        f"PAST TICKETS:\n{_format_hits(hits)}\n"
    )
    payload = complete_json(
        system=SYSTEM_PROMPT,
        user=user_prompt,
        mock_response=_mock_estimate(hits),
    )

    # Defence in depth: even if Claude hallucinates a ticket id, reject the
    # estimate unless every cited id was actually in the retrieved set.
    retrieved_ids = {h.ticket_id for h in hits}
    cited = [CitedTicket(**c) for c in payload.get("cited_tickets", [])]
    grounded = [c for c in cited if c.ticket_id in retrieved_ids]
    if len(grounded) < 2:
        logger.error(
            "estimator.ungrounded_citations request_id=%s cited=%s retrieved=%s",
            request.id, [c.ticket_id for c in cited], list(retrieved_ids),
        )
        raise ValueError("Estimator citations did not match retrieved tickets")

    payload["cited_tickets"] = [c.model_dump() for c in grounded]

    try:
        return Estimate(**payload)
    except ValidationError as exc:
        logger.exception("Estimate failed schema validation: %s", payload)
        raise ValueError(f"Estimate failed validation: {exc}") from exc
