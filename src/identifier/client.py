"""Resolve which client a request is about.

Resolution order:
  1. Email sender domain → ``clients.json::by_domain``
  2. Slack channel id   → ``clients.json::by_slack_channel``
  3. Body mentions a known client name (case-insensitive contains)
  4. Otherwise → flag for human resolution
"""

from __future__ import annotations

import re

from src.config import clients_map
from src.models import IdentifiedRequest, IncomingRequest

_EMAIL_DOMAIN_RE = re.compile(r"@([\w.-]+)$")


def _domain_of(sender: str) -> str | None:
    m = _EMAIL_DOMAIN_RE.search(sender or "")
    return m.group(1).lower() if m else None


def identify_client(request: IncomingRequest) -> IdentifiedRequest:
    mapping = clients_map()

    # 1. Email domain
    if request.channel == "gmail":
        domain = _domain_of(request.sender)
        if domain and domain in mapping["by_domain"]:
            entry = mapping["by_domain"][domain]
            return IdentifiedRequest(
                request=request,
                client_id=entry["id"],
                client_name=entry["name"],
                resolution_notes=f"matched email domain {domain}",
            )

    # 2. Slack channel
    if request.channel == "slack":
        channel_id = request.raw_metadata.get("channel_id")
        client_id = mapping["by_slack_channel"].get(channel_id)
        if client_id:
            name = _name_for(client_id)
            return IdentifiedRequest(
                request=request,
                client_id=client_id,
                client_name=name,
                resolution_notes=f"matched slack channel {channel_id}",
            )

    # 3. Body mentions a known client name
    body_lower = (request.body or "").lower()
    for entry in mapping["by_domain"].values():
        if entry["name"].lower() in body_lower:
            return IdentifiedRequest(
                request=request,
                client_id=entry["id"],
                client_name=entry["name"],
                resolution_notes="matched client name in body",
            )

    # 4. Unresolved
    return IdentifiedRequest(
        request=request,
        client_id=None,
        client_name=None,
        needs_human_resolution=True,
        resolution_notes="no domain/channel/name match",
    )


def _name_for(client_id: str) -> str | None:
    for entry in clients_map()["by_domain"].values():
        if entry["id"] == client_id:
            return entry["name"]
    return None
