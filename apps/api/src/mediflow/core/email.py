"""Email adapter boundary and local file-based adapter for development."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from mediflow.core.base import utc_now
from mediflow.core.ulid import new_ulid

DEFAULT_OUTBOX_DIR = Path(__file__).resolve().parents[3] / ".outbox"


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to: str
    subject: str
    body: str


class EmailAdapter(ABC):
    """Delivers an email; implementations own delivery and timeouts."""

    @abstractmethod
    def send(self, message: EmailMessage) -> None:
        """Deliver one message or raise if delivery failed."""


class LocalEmailAdapter(EmailAdapter):
    """Writes each email as a separate JSON file (gitignored)."""

    def __init__(self, directory: Path = DEFAULT_OUTBOX_DIR) -> None:
        self._directory = directory

    def send(self, message: EmailMessage) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        sent_at: datetime = utc_now()
        payload = {
            "to": message.to,
            "subject": message.subject,
            "body": message.body,
            "sent_at": sent_at.isoformat().replace("+00:00", "Z"),
        }
        target = self._directory / f"{new_ulid()}.json"
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
