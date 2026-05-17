"""Common interface for intake adapters."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterable

from src.models import IncomingRequest


def new_request_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class IntakeAdapter(ABC):
    channel: str

    @abstractmethod
    def fetch(self) -> Iterable[IncomingRequest]:
        """Return new requests since the last fetch."""
