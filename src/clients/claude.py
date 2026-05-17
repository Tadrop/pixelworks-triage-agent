"""Thin wrapper over the Anthropic SDK with prompt caching and a mock fallback.

When ``MOCK_MODE=true`` (or no API key is configured) the wrapper short-circuits
to a deterministic rule-based stub so the rest of the pipeline can be tested
end-to-end. The mock is only used for JSON-shaped requests — callers pass a
``mock_response`` payload alongside the live prompt.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from src.config import settings

logger = logging.getLogger(__name__)

# Re-raised as :class:`ClaudeError` so callers don't depend on the SDK type.
try:  # pragma: no cover - import-time
    from anthropic import Anthropic, APIError  # type: ignore
except Exception:  # pragma: no cover - SDK optional in pure-mock environments
    Anthropic = None  # type: ignore
    APIError = Exception  # type: ignore


class ClaudeError(RuntimeError):
    """Wraps any Anthropic SDK failure with the raw response attached."""

    def __init__(self, message: str, *, raw: Any = None) -> None:
        super().__init__(message)
        self.raw = raw


def _live_client() -> Any:
    if Anthropic is None:
        raise ClaudeError("anthropic SDK not installed but MOCK_MODE=false")
    if not settings().anthropic_api_key:
        raise ClaudeError("ANTHROPIC_API_KEY is not set")
    return Anthropic(api_key=settings().anthropic_api_key)


def complete_json(
    *,
    system: str,
    user: str,
    mock_response: dict,
    max_tokens: int = 1024,
) -> dict:
    """Call Claude and parse a JSON object out of the response.

    In mock mode the supplied ``mock_response`` is returned verbatim — callers
    are responsible for producing a realistic shape.
    """

    if settings().mock_mode:
        return mock_response

    client = _live_client()
    try:
        resp = client.messages.create(
            model=settings().claude_model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
        )
    except APIError as exc:
        logger.exception("Claude API error")
        raise ClaudeError(str(exc), raw=getattr(exc, "response", None)) from exc

    text = "".join(block.text for block in resp.content if getattr(block, "type", None) == "text")
    try:
        return json.loads(_extract_json(text))
    except json.JSONDecodeError as exc:
        logger.error("Claude returned non-JSON output: %s", text)
        raise ClaudeError("Claude response was not valid JSON", raw=text) from exc


def _extract_json(text: str) -> str:
    """Strip code fences if Claude wrapped the JSON in ```json ... ```."""

    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else stripped
        if stripped.endswith("```"):
            stripped = stripped.rsplit("```", 1)[0]
    return stripped.strip()
