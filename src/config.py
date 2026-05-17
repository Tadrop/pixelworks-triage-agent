"""Runtime configuration loaded from environment variables and JSON fixtures."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    mock_mode: bool = field(default_factory=lambda: _env_bool("MOCK_MODE", True))
    anthropic_api_key: str | None = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY"))
    claude_model: str = field(default_factory=lambda: os.getenv("CLAUDE_MODEL", "claude-opus-4-7"))

    slack_bot_token: str | None = field(default_factory=lambda: os.getenv("SLACK_BOT_TOKEN"))
    slack_emergency_channel: str = field(
        default_factory=lambda: os.getenv("SLACK_EMERGENCY_CHANNEL", "#emergencies")
    )
    slack_default_channel: str = field(
        default_factory=lambda: os.getenv("SLACK_DEFAULT_CHANNEL", "#triage")
    )

    gmail_user: str = field(default_factory=lambda: os.getenv("GMAIL_USER", ""))
    ticket_provider: str = field(default_factory=lambda: os.getenv("TICKET_PROVIDER", "mock"))
    clickup_token: str | None = field(default_factory=lambda: os.getenv("CLICKUP_API_TOKEN"))
    clickup_list_id: str | None = field(default_factory=lambda: os.getenv("CLICKUP_LIST_ID"))

    webhook_shared_secret: str = field(
        default_factory=lambda: os.getenv("WEBHOOK_SHARED_SECRET", "change-me")
    )

    gmail_poll_seconds: int = field(
        default_factory=lambda: int(os.getenv("GMAIL_POLL_SECONDS", "60"))
    )
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))


@lru_cache(maxsize=1)
def settings() -> Settings:
    return Settings()


@lru_cache(maxsize=1)
def clients_map() -> dict:
    return json.loads((FIXTURES / "clients.json").read_text())


@lru_cache(maxsize=1)
def developers() -> list[dict]:
    return json.loads((FIXTURES / "developers.json").read_text())


@lru_cache(maxsize=1)
def past_tickets() -> list[dict]:
    return json.loads((FIXTURES / "past_tickets.json").read_text())


# SLA terms — never commit outside these bounds in client acknowledgements.
SLA = {
    "emergency": "Within 1 hour",
    "high": "Within 1 business day",
    "medium": "Within 3 business days",
    "low": "Within 5 business days",
}
