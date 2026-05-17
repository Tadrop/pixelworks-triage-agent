"""Intake adapters — normalise inbound channels into IncomingRequest objects."""

from src.intake.gmail import GmailIntake
from src.intake.slack import SlackIntake
from src.intake.webhook import WebhookIntake, verify_webhook_signature

__all__ = ["GmailIntake", "SlackIntake", "WebhookIntake", "verify_webhook_signature"]
