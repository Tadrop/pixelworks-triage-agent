"""Claude-powered request classifier.

The live path sends a single JSON-mode prompt to Claude. The mock path applies
a deterministic keyword heuristic so the rest of the pipeline can be exercised
in CI without API keys. Both paths return the same :class:`Classification`
schema, so downstream code can't tell them apart.
"""

from __future__ import annotations

import logging
import re

from src.clients.claude import complete_json
from src.models import Classification, IncomingRequest, RequestType, Urgency

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """You triage website-maintenance requests for PixelWorks Web Agency.

Return a single JSON object with these keys:
- request_type: one of [content_update, bug_fix, design_change, plugin_issue, urgent_outage]
- urgency: one of [low, medium, high, emergency]
- is_ambiguous: bool — true ONLY if you genuinely cannot pick a request_type without more info
- clarifying_questions: list of strings (REQUIRED if is_ambiguous; otherwise empty list)
- extracted_problem_description: one or two sentences summarising the issue

Rules:
- "site is down", "outage", "payment broken", "checkout broken", "500 error sitewide" => urgent_outage + emergency
- Vague one-liners like "site is broken" without specifics => is_ambiguous=true
- Never invent a deadline. Never assume context the user didn't give.
- Output JSON only, no prose, no code fence.
"""


# ---------------------------------------------------------------------------
# Mock heuristic — used when MOCK_MODE=true so CI/tests don't need a real key.
# ---------------------------------------------------------------------------

EMERGENCY_PATTERNS = [
    r"\bsite (is )?down\b",
    r"\boutage\b",
    r"\bpayment(s)? (is |are )?(broken|failing|declined)\b",
    r"\bcheckout (is )?broken\b",
    r"\b500 error\b",
    r"\bcan't (log ?in|access)\b",
    r"\bemergency\b",
    r"\bsite.*not loading\b",
    r"\bblank (white )?page\b",
]

TYPE_KEYWORDS: dict[RequestType, list[str]] = {
    RequestType.URGENT_OUTAGE: [
        "outage", "site down", "site is down", "ssl expired", "checkout broken",
        "payment broken", "500 error", "white page", "can't log in", "blank page",
    ],
    RequestType.PLUGIN_ISSUE: ["plugin", "woocommerce", "yoast", "stripe plugin"],
    RequestType.BUG_FIX: [
        "bug", "broken", "not working", "error", "doesn't work", "404",
        "form", "menu", "search", "timezone",
    ],
    RequestType.DESIGN_CHANGE: [
        "design", "color", "colour", "font", "layout", "redesign", "hero",
        "animation", "look", "branding",
    ],
    RequestType.CONTENT_UPDATE: [
        "update", "change", "add", "replace", "copy", "image", "photo",
        "text", "blog", "testimonial", "hours",
    ],
}


# Concrete-noun markers that disambiguate even very short messages
# (e.g. "Update homepage hero image" is short but specific).
SPECIFIC_NOUNS = {
    "homepage", "page", "menu", "header", "footer", "button", "form", "image",
    "photo", "video", "logo", "link", "post", "blog", "checkout", "cart",
    "newsletter", "search", "ssl", "plugin", "stripe", "woocommerce",
    "url", "hero", "banner", "pricing", "contact", "about", "team", "hours",
    "colour", "color", "font", "404", "redirect", "navigation", "nav",
    "product", "category", "tag", "booking", "calendar", "testimonial",
}


def _has_specific_noun(text: str) -> bool:
    tokens = (t.strip(".,!?;:\"'()[]") for t in text.split())
    return any(t in SPECIFIC_NOUNS for t in tokens)


def _mock_classification(req: IncomingRequest) -> dict:
    text = f"{req.subject or ''} {req.body}".lower().strip()
    word_count = len(text.split())

    # Emergency takes precedence over everything.
    is_emergency = any(re.search(p, text) for p in EMERGENCY_PATTERNS)
    if is_emergency:
        return {
            "request_type": RequestType.URGENT_OUTAGE.value,
            "urgency": Urgency.EMERGENCY.value,
            "is_ambiguous": False,
            "clarifying_questions": [],
            "extracted_problem_description": (req.body or "")[:240],
        }

    # Ambiguous: short message with no concrete noun to anchor on.
    if word_count <= 8 and not _has_specific_noun(text):
        return {
            "request_type": RequestType.BUG_FIX.value,
            "urgency": Urgency.MEDIUM.value,
            "is_ambiguous": True,
            "clarifying_questions": [
                "Which page or feature is affected?",
                "What did you see vs. what you expected?",
                "When did this start happening?",
            ],
            "extracted_problem_description": req.body or "",
        }

    # Score against type keyword sets.
    scores = {
        rtype: sum(1 for kw in kws if kw in text)
        for rtype, kws in TYPE_KEYWORDS.items()
    }
    request_type = max(scores, key=scores.get) if any(scores.values()) else RequestType.CONTENT_UPDATE

    urgency = Urgency.MEDIUM
    if request_type == RequestType.URGENT_OUTAGE:
        urgency = Urgency.EMERGENCY
    elif any(w in text for w in ("urgent", "asap", "today", "right now")):
        urgency = Urgency.HIGH
    elif request_type == RequestType.CONTENT_UPDATE:
        urgency = Urgency.LOW

    return {
        "request_type": request_type.value,
        "urgency": urgency.value,
        "is_ambiguous": False,
        "clarifying_questions": [],
        "extracted_problem_description": (req.body or "")[:240],
    }


def classify(request: IncomingRequest) -> Classification:
    user_prompt = (
        f"Channel: {request.channel}\n"
        f"From: {request.sender}\n"
        f"Subject: {request.subject or '(none)'}\n"
        f"Body:\n{request.body}\n"
    )
    payload = complete_json(
        system=SYSTEM_PROMPT,
        user=user_prompt,
        mock_response=_mock_classification(request),
    )
    return Classification(**payload)
