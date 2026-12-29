"""Transactional outbox: enqueue in the caller's transaction, publish after commit."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from mediflow.core.base import utc_now
from mediflow.core.email import EmailAdapter, EmailMessage
from mediflow.core.security import Crypto, DecryptionError
from mediflow.modules.identity.models import OutboxEvent

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
STALE_ATTEMPT_MINUTES = 5
STAFF_INVITE_EVENT = "staff.invite"
STAFF_LOCKOUT_ALERT_EVENT = "staff.lockout_alert"
STAFF_PASSWORD_RESET_EVENT = "staff.password_reset"
STAFF_PASSWORD_CHANGED_EVENT = "staff.password_changed"


@dataclass(frozen=True, slots=True)
class PublishReport:
    published: int
    retried: int
    failed: int


@dataclass(frozen=True, slots=True)
class _ClaimedEvent:
    id: int
    type: str
    encrypted_payload: str
    attempts: int


def enqueue_event(
    session: Session, event_type: str, payload: dict[str, Any], crypto: Crypto
) -> OutboxEvent:
    """Stage an encrypted outbox row in the caller's transaction (never commits)."""

    event = OutboxEvent(
        type=event_type,
        encrypted_payload=crypto.encrypt(json.dumps(payload, separators=(",", ":"))),
        attempts=0,
    )
    session.add(event)
    return event


def _claim_pending(engine: Engine, batch_size: int) -> list[_ClaimedEvent]:
    """Atomically claim pending rows with FOR UPDATE SKIP LOCKED, then commit."""

    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    with Session(engine) as session:
        rows = (
            session.execute(
                select(OutboxEvent)
                .where(
                    OutboxEvent.published_at.is_(None),
                    OutboxEvent.failed_at.is_(None),
                    OutboxEvent.encrypted_payload.is_not(None),
                    OutboxEvent.attempts < MAX_ATTEMPTS,
                )
                .order_by(OutboxEvent.id)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
            .scalars()
            .all()
        )
        claimed = [
            _ClaimedEvent(
                id=row.id,
                type=row.type,
                encrypted_payload=row.encrypted_payload or "",
                attempts=row.attempts + 1,
            )
            for row in rows
        ]
        for row in rows:
            row.attempts += 1
            row.updated_at = utc_now()
        session.commit()
        return claimed


def _payload_to_message(event_type: str, payload: dict[str, Any]) -> EmailMessage:
    if event_type not in (
        STAFF_INVITE_EVENT,
        STAFF_LOCKOUT_ALERT_EVENT,
        STAFF_PASSWORD_RESET_EVENT,
        STAFF_PASSWORD_CHANGED_EVENT,
    ):
        raise ValueError(f"Unsupported outbox event type: {event_type}")
    return EmailMessage(to=payload["to"], subject=payload["subject"], body=payload["body"])


def _finish(
    engine: Engine,
    event_id: int,
    *,
    published_at: datetime | None = None,
    failed_at: datetime | None = None,
    clear_payload: bool = False,
) -> None:
    values: dict[str, Any] = {"updated_at": utc_now()}
    if published_at is not None:
        values["published_at"] = published_at
    if failed_at is not None:
        values["failed_at"] = failed_at
    if clear_payload:
        values["encrypted_payload"] = None
    with Session(engine) as session:
        session.execute(update(OutboxEvent).where(OutboxEvent.id == event_id).values(**values))
        session.commit()


def _expire_stale_max_attempts(engine: Engine, now: datetime) -> int:
    """Fail max-attempt rows idle beyond the timeout before claiming and wipe their payload."""

    cutoff = now - timedelta(minutes=STALE_ATTEMPT_MINUTES)
    with Session(engine) as session:
        result = session.execute(
            update(OutboxEvent)
            .where(
                OutboxEvent.attempts >= MAX_ATTEMPTS,
                OutboxEvent.published_at.is_(None),
                OutboxEvent.failed_at.is_(None),
                OutboxEvent.updated_at < cutoff,
            )
            .values(failed_at=now, encrypted_payload=None, updated_at=now)
        )
        assert isinstance(result, CursorResult)
        session.commit()
        return result.rowcount


def publish_pending(
    engine: Engine, adapter: EmailAdapter, crypto: Crypto, *, batch_size: int = 50
) -> PublishReport:
    """Expire stuck max-attempt rows, then send claimed events outside any transaction."""

    failed = _expire_stale_max_attempts(engine, utc_now())
    published = 0
    retried = 0
    for event in _claim_pending(engine, batch_size):
        try:
            payload = json.loads(crypto.decrypt(event.encrypted_payload))
            if not isinstance(payload, dict):
                raise ValueError("Outbox payload must be a JSON object")
            message = _payload_to_message(event.type, payload)
            adapter.send(message)
        except (DecryptionError, KeyError, TypeError, ValueError, OSError) as exc:
            # Log only the exception class name; payloads and tokens must never reach logs.
            logger.warning(
                "Outbox event %s type=%s delivery failed (%s)",
                event.id,
                event.type,
                type(exc).__name__,
            )
            if event.attempts >= MAX_ATTEMPTS:
                _finish(engine, event.id, failed_at=utc_now(), clear_payload=True)
                failed += 1
            else:
                retried += 1
            continue

        _finish(engine, event.id, published_at=utc_now(), clear_payload=True)
        published += 1

    return PublishReport(published=published, retried=retried, failed=failed)
