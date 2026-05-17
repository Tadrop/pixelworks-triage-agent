"""Structured logging for the triage agent.

Sender identifiers are hashed so raw emails never land in shared logs.
"""

from __future__ import annotations

import hashlib
import logging
import sys
from typing import Any

from src.config import settings


def hash_sender(sender: str) -> str:
    return hashlib.sha256(sender.encode("utf-8")).hexdigest()[:12]


def configure_logging() -> None:
    level = getattr(logging, settings().log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s :: %(message)s",
        stream=sys.stdout,
    )


def log_intake(logger: logging.Logger, *, channel: str, sender: str, request_id: str) -> None:
    logger.info(
        "intake channel=%s sender_hash=%s request_id=%s",
        channel,
        hash_sender(sender),
        request_id,
    )


def safe_extra(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip fields likely to contain raw bodies before logging."""

    redacted = {**payload}
    for key in ("body", "raw_body", "html", "text"):
        if key in redacted:
            redacted[key] = "<redacted>"
    return redacted
