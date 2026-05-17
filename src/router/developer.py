"""Pick a developer for a triaged request.

Scoring rules (cheap, deterministic, auditable):
  +3  specialty matches request_type
  +1  per hour of free capacity remaining (encourages levelling)
  -10 if developer is over capacity

Ties are broken by id for reproducibility.
"""

from __future__ import annotations

import logging

from src.config import developers
from src.models import Classification, DeveloperAssignment, Estimate

logger = logging.getLogger(__name__)


def route_to_developer(
    classification: Classification,
    estimate: Estimate | None,
) -> DeveloperAssignment:
    candidates = developers()
    hours = estimate.hours if isinstance(estimate, Estimate) else 1.0

    scored: list[tuple[float, dict]] = []
    for dev in candidates:
        free = dev["max_weekly_hours"] - dev["current_workload_hours"]
        score = free  # baseline
        if classification.request_type.value in dev["specialties"]:
            score += 3
        if free < hours:
            score -= 10
        scored.append((score, dev))

    scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    best_score, best = scored[0]

    rationale_bits = []
    if classification.request_type.value in best["specialties"]:
        rationale_bits.append(f"specialty match ({classification.request_type.value})")
    rationale_bits.append(
        f"{best['max_weekly_hours'] - best['current_workload_hours']:.1f}h free this week"
    )
    if isinstance(estimate, Estimate):
        rationale_bits.append(f"estimated effort {estimate.hours}h")
    rationale = "; ".join(rationale_bits)

    logger.info(
        "router.assign developer=%s score=%.2f request_type=%s",
        best["id"], best_score, classification.request_type.value,
    )
    return DeveloperAssignment(
        developer_id=best["id"],
        developer_name=best["name"],
        rationale=rationale,
    )
