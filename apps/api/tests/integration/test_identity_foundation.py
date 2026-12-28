from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from mediflow.core.base import utc_now
from mediflow.core.config import Settings
from mediflow.core.email import EmailAdapter, EmailMessage, LocalEmailAdapter
from mediflow.core.grants import apply_grants
from mediflow.core.security import Crypto, hash_token
from mediflow.modules.identity.models import Account, AuthToken, OutboxEvent
from mediflow.modules.identity.models import Session as AccountSession
from mediflow.modules.identity.outbox import (
    MAX_ATTEMPTS,
    STAFF_INVITE_EVENT,
    PublishReport,
    enqueue_event,
    publish_pending,
)
from mediflow.modules.identity.service import INVITE_TTL_HOURS, IdentityService
from tests.conftest import run_alembic

pytestmark = pytest.mark.integration

_IDENTITY_TABLES = (
    "accounts",
    "mfa_devices",
    "recovery_codes",
    "sessions",
    "auth_tokens",
    "outbox_events",
)


class FailingEmailAdapter(EmailAdapter):
    def __init__(self, failures: int) -> None:
        self._remaining = failures
        self.sent: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        if self._remaining > 0:
            self._remaining -= 1
            raise OSError("simulated delivery failure token=should-not-be-logged")
        self.sent.append(message)


def _table_names(engine: Engine) -> set[str]:
    with engine.connect() as connection:
        return set(
            connection.execute(
                text(
                    "SELECT TABLE_NAME FROM information_schema.tables "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'"
                )
            ).scalars()
        )


def _cleanup(db_engine: Engine) -> None:
    with db_engine.begin() as connection:
        for table in reversed(_IDENTITY_TABLES):
            connection.execute(text(f"DELETE FROM {table}"))


def _all_stored_text(db_engine: Engine) -> str:
    parts: list[str] = []
    with db_engine.connect() as connection:
        for table in _IDENTITY_TABLES:
            for row in connection.execute(text(f"SELECT * FROM {table}")):
                parts.extend(str(value) for value in row if value is not None)
    return "\n".join(parts)


def test_migration_upgrade_and_downgrade(
    migrated_test_db: None,
    test_migrator_url: str,
    migrator_engine: Engine,
    app_user: str,
) -> None:
    assert set(_IDENTITY_TABLES).issubset(_table_names(migrator_engine))

    run_alembic("downgrade", "base", test_migrator_url)
    assert set(_IDENTITY_TABLES).isdisjoint(_table_names(migrator_engine))

    run_alembic("upgrade", "head", test_migrator_url)
    assert set(_IDENTITY_TABLES).issubset(_table_names(migrator_engine))
    apply_grants(migrator_engine, app_user)


def test_unique_email_and_status_check(migrated_test_db: None, db_engine: Engine) -> None:
    _cleanup(db_engine)
    try:
        with Session(db_engine) as session:
            session.add(
                Account(
                    type="staff",
                    public_id="01J00000000000000000000000",
                    email="dup@example.com",
                    status="invited",
                )
            )
            session.commit()

        with Session(db_engine) as session:
            session.add(
                Account(
                    type="staff",
                    public_id="01J00000000000000000000001",
                    email="DUP@example.com",
                    status="invited",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        with Session(db_engine) as session:
            session.add(
                Account(
                    type="staff",
                    public_id="01J00000000000000000000002",
                    email="bad-status@example.com",
                    status="bogus",
                )
            )
            with pytest.raises(OperationalError) as excinfo:
                session.commit()
            assert excinfo.value.orig is not None
            assert excinfo.value.orig.args[0] == 3819
            session.rollback()

        with Session(db_engine) as session:
            assert (
                session.scalar(select(Account).where(Account.email == "dup@example.com"))
                is not None
            )
    finally:
        _cleanup(db_engine)


def test_invite_stores_no_raw_token_and_outbox_sends_email(
    migrated_test_db: None,
    db_engine: Engine,
    crypto: Crypto,
    email_adapter: LocalEmailAdapter,
    settings: Settings,
    tmp_path: Path,
) -> None:
    _cleanup(db_engine)
    try:
        with Session(db_engine) as session:
            service = IdentityService(session, crypto, settings.app_origin)
            result = service.invite_staff("invite@example.com")
            session.commit()
            assert len(result.public_id) == 26

        with Session(db_engine) as session:
            account = session.scalar(select(Account).where(Account.email == "invite@example.com"))
            assert account is not None
            assert account.status == "invited"
            assert account.password_hash is None
            token_row = session.scalar(select(AuthToken).where(AuthToken.account_id == account.id))
            event = session.scalar(
                select(OutboxEvent).where(OutboxEvent.type == STAFF_INVITE_EVENT)
            )
            assert token_row is not None and event is not None
            assert token_row.purpose == "invite"
            assert token_row.used_at is None
            assert token_row.expires_at - token_row.created_at == timedelta(hours=INVITE_TTL_HOURS)
            assert event.encrypted_payload is not None
            assert "invite@example.com" not in event.encrypted_payload

            payload = json.loads(crypto.decrypt(event.encrypted_payload))
            assert payload["to"] == "invite@example.com"
            raw_token = payload["body"].rsplit("token=", 1)[1]
            assert hash_token(raw_token) == token_row.token_hash
            assert raw_token not in _all_stored_text(db_engine)

        report = publish_pending(db_engine, email_adapter, crypto)
        assert report.published == 1
        files = list((tmp_path / ".outbox").glob("*.json"))
        assert len(files) == 1
        sent = json.loads(files[0].read_text(encoding="utf-8"))
        assert sent["to"] == "invite@example.com"
        assert raw_token in sent["body"]

        with Session(db_engine) as session:
            event = session.scalar(select(OutboxEvent))
            assert event is not None
            assert event.published_at is not None
            assert event.encrypted_payload is None
        assert raw_token not in _all_stored_text(db_engine)
    finally:
        _cleanup(db_engine)


def test_outbox_send_and_retry(
    migrated_test_db: None, db_engine: Engine, crypto: Crypto, caplog: pytest.LogCaptureFixture
) -> None:
    _cleanup(db_engine)
    adapter = FailingEmailAdapter(failures=1)
    try:
        with Session(db_engine) as session:
            enqueue_event(
                session,
                STAFF_INVITE_EVENT,
                {"to": "retry@example.com", "subject": "Invite", "body": "link=retry"},
                crypto,
            )
            session.commit()

        with caplog.at_level("WARNING"):
            first = publish_pending(db_engine, adapter, crypto)
        assert first.retried == 1 and first.published == 0
        assert "should-not-be-logged" not in caplog.text
        assert "link=retry" not in caplog.text
        with Session(db_engine) as session:
            event = session.scalar(select(OutboxEvent))
            assert event is not None and event.attempts == 1
            assert event.published_at is None and event.failed_at is None
            assert event.encrypted_payload is not None

        second = publish_pending(db_engine, adapter, crypto)
        assert second.published == 1
        assert len(adapter.sent) == 1
        with Session(db_engine) as session:
            event = session.scalar(select(OutboxEvent))
            assert event is not None and event.attempts == 2
            assert event.published_at is not None and event.encrypted_payload is None

        always_failing = FailingEmailAdapter(failures=100)
        with Session(db_engine) as session:
            enqueue_event(
                session,
                STAFF_INVITE_EVENT,
                {"to": "fail@example.com", "subject": "Invite", "body": "link=secret"},
                crypto,
            )
            session.commit()

        for attempt in range(1, MAX_ATTEMPTS):
            report = publish_pending(db_engine, always_failing, crypto)
            assert report.retried == 1
            with Session(db_engine) as session:
                event = session.scalar(
                    select(OutboxEvent).where(
                        OutboxEvent.published_at.is_(None), OutboxEvent.failed_at.is_(None)
                    )
                )
                assert event is not None and event.attempts == attempt

        final = publish_pending(db_engine, always_failing, crypto)
        assert final.failed == 1 and final.published == 0
        with Session(db_engine) as session:
            failed = session.scalar(select(OutboxEvent).where(OutboxEvent.failed_at.is_not(None)))
            assert failed is not None and failed.attempts == MAX_ATTEMPTS
            assert failed.encrypted_payload is None
        assert publish_pending(db_engine, always_failing, crypto) == PublishReport(0, 0, 0)
    finally:
        _cleanup(db_engine)


def test_disable_revokes_all_sessions(
    migrated_test_db: None, db_engine: Engine, crypto: Crypto
) -> None:
    _cleanup(db_engine)
    try:
        with Session(db_engine) as session:
            account = Account(
                type="staff",
                public_id="01J00000000000000000000010",
                email="staff@example.com",
                status="active",
            )
            session.add(account)
            session.flush()
            now = utc_now().replace(tzinfo=None)
            already_revoked = now - timedelta(days=1)
            tokens = [
                hash_token("session-token-1"),
                hash_token("session-token-2"),
                hash_token("session-token-3"),
            ]
            session.add_all(
                [
                    AccountSession(
                        account_id=account.id,
                        token_hash=tokens[0],
                        last_seen_at=now,
                        expires_at=now + timedelta(hours=12),
                    ),
                    AccountSession(
                        account_id=account.id,
                        token_hash=tokens[1],
                        last_seen_at=now,
                        expires_at=now + timedelta(hours=12),
                    ),
                    AccountSession(
                        account_id=account.id,
                        token_hash=tokens[2],
                        last_seen_at=now,
                        expires_at=now + timedelta(hours=12),
                        revoked_at=already_revoked,
                    ),
                ]
            )
            session.commit()

        with Session(db_engine) as session:
            service = IdentityService(session, crypto, "http://localhost:3000")
            assert service.disable_account("unknown@example.com") == 0
            assert service.disable_account("STAFF@example.com") == 2
            session.commit()

        with Session(db_engine) as session:
            disabled_account = session.scalar(
                select(Account).where(Account.email == "staff@example.com")
            )
            assert disabled_account is not None and disabled_account.status == "disabled"
            sessions = session.scalars(select(AccountSession).order_by(AccountSession.id)).all()
            assert len(sessions) == 3
            assert all(row.revoked_at is not None for row in sessions)
            assert sessions[2].revoked_at == already_revoked
    finally:
        _cleanup(db_engine)
