from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError, OperationalError, StatementError
from sqlalchemy.orm import Session

import mediflow.worker as worker_module
from mediflow.core.base import UTC_DATETIME_6, utc_now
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
from mediflow.worker import create_celery_app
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
            now = utc_now()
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


def test_invite_staff_reinvites_invited_and_rejects_active_or_disabled(
    migrated_test_db: None, db_engine: Engine, crypto: Crypto, settings: Settings
) -> None:
    _cleanup(db_engine)
    t1 = datetime(2026, 12, 29, 8, 0, 0, 123456, tzinfo=UTC)
    t2 = t1 + timedelta(minutes=15)
    prior_used = t1 - timedelta(hours=1)
    email = "reinvite@example.com"
    extra_hash = hash_token("seeded-extra-unused-invite")
    used_hash = hash_token("seeded-already-used-invite")
    reset_hash = hash_token("seeded-unused-reset-token")

    try:
        with Session(db_engine) as session:
            service = IdentityService(session, crypto, settings.app_origin, now=lambda: t1)
            first = service.invite_staff("  ReInvite@Example.com ")
            session.commit()
            assert len(first.public_id) == 26
            assert first.expires_at == t1 + timedelta(hours=INVITE_TTL_HOURS)

        with Session(db_engine) as session:
            account = session.scalar(select(Account).where(Account.email == email))
            assert account is not None
            account_id = account.id
            first_token = session.scalar(
                select(AuthToken).where(AuthToken.account_id == account_id)
            )
            assert first_token is not None and first_token.used_at is None
            first_token_hash = first_token.token_hash
            session.add_all(
                [
                    AuthToken(
                        account_id=account_id,
                        purpose="invite",
                        token_hash=extra_hash,
                        created_at=t1 - timedelta(minutes=5),
                        expires_at=t1 + timedelta(hours=INVITE_TTL_HOURS),
                    ),
                    AuthToken(
                        account_id=account_id,
                        purpose="invite",
                        token_hash=used_hash,
                        created_at=prior_used - timedelta(hours=1),
                        expires_at=prior_used + timedelta(hours=47),
                        used_at=prior_used,
                    ),
                    AuthToken(
                        account_id=account_id,
                        purpose="reset",
                        token_hash=reset_hash,
                        created_at=t1,
                        expires_at=t1 + timedelta(hours=1),
                    ),
                ]
            )
            session.commit()

        with Session(db_engine) as session:
            service = IdentityService(session, crypto, settings.app_origin, now=lambda: t2)
            second = service.invite_staff(email)
            session.commit()
            assert second.public_id == first.public_id
            assert second.expires_at == t2 + timedelta(hours=INVITE_TTL_HOURS)

        with Session(db_engine) as session:
            accounts = session.scalars(select(Account).where(Account.email == email)).all()
            assert len(accounts) == 1
            assert accounts[0].id == account_id
            assert accounts[0].public_id == first.public_id
            assert accounts[0].status == "invited"

            tokens = session.scalars(
                select(AuthToken).where(AuthToken.account_id == account_id)
            ).all()
            assert len(tokens) == 5
            by_hash = {row.token_hash: row for row in tokens}
            # All previously unused invite tokens are consumed at exactly t2 (aware UTC).
            first_used_at = by_hash[first_token_hash].used_at
            assert first_used_at is not None and first_used_at.tzinfo is UTC
            assert first_used_at == t2
            extra_used_at = by_hash[extra_hash].used_at
            assert extra_used_at is not None and extra_used_at.tzinfo is UTC
            assert extra_used_at == t2
            # Already-used invite tokens and non-invite tokens are untouched.
            assert by_hash[used_hash].used_at == prior_used
            assert by_hash[reset_hash].used_at is None

            unused_invite_rows = [
                row for row in tokens if row.purpose == "invite" and row.used_at is None
            ]
            assert len(unused_invite_rows) == 1
            new_token = unused_invite_rows[0]
            assert new_token.token_hash not in {first_token_hash, extra_hash, used_hash}
            assert new_token.created_at == t2
            assert new_token.expires_at == t2 + timedelta(hours=INVITE_TTL_HOURS)

            events = session.scalars(select(OutboxEvent).order_by(OutboxEvent.id)).all()
            assert len(events) == 2
            raws: list[str] = []
            for event in events:
                assert event.type == STAFF_INVITE_EVENT and event.encrypted_payload is not None
                payload = json.loads(crypto.decrypt(event.encrypted_payload))
                assert payload["to"] == email
                raws.append(payload["body"].rsplit("token=", 1)[1])
            assert raws[0] != raws[1]
            assert {hash_token(raw) for raw in raws} == {first_token_hash, new_token.token_hash}

        stored_text = _all_stored_text(db_engine)
        for raw in raws:
            assert raw not in stored_text

        for status in ("active", "disabled"):
            with Session(db_engine) as session:
                account = session.get(Account, account_id)
                assert account is not None
                account.status = status
                session.commit()

            with Session(db_engine) as session:
                service = IdentityService(session, crypto, settings.app_origin, now=lambda: t2)
                with pytest.raises(ValueError) as exc_info:
                    service.invite_staff(f"  {email.upper()} ")
                assert exc_info.type is ValueError
                assert str(exc_info.value) == (
                    f"Cannot invite staff: account with this email already has status '{status}'"
                )
                session.rollback()

            with Session(db_engine) as session:
                accounts = session.scalars(select(Account).where(Account.email == email)).all()
                assert len(accounts) == 1
                assert accounts[0].status == status
                assert accounts[0].public_id == first.public_id
                remaining_tokens = session.scalars(
                    select(AuthToken).where(AuthToken.account_id == account_id)
                ).all()
                assert len(remaining_tokens) == 5
                assert len(session.scalars(select(OutboxEvent)).all()) == 2

        # A non-staff account holding the email is also never re-invited.
        with Session(db_engine) as session:
            session.add(
                Account(
                    type="patient",
                    public_id="01J00000000000000000000050",
                    email="patient@example.com",
                    status="invited",
                )
            )
            session.commit()
        with Session(db_engine) as session:
            service = IdentityService(session, crypto, settings.app_origin, now=lambda: t2)
            with pytest.raises(ValueError) as patient_exc:
                service.invite_staff("patient@example.com")
            assert patient_exc.type is ValueError
            assert str(patient_exc.value) == (
                "Cannot invite staff: email belongs to an account of type 'patient'"
            )
            session.rollback()
    finally:
        _cleanup(db_engine)


def test_utc_datetime_6_type_decorator_enforces_utc_round_trip(
    migrated_test_db: None, db_engine: Engine
) -> None:
    _cleanup(db_engine)
    naive_message = "Naive datetime is not allowed; use a timezone-aware datetime"
    naive_value = datetime(2026, 12, 29, 9, 30, 0, 555555)
    dialect = mysql.dialect()

    assert UTC_DATETIME_6.cache_ok is True
    with pytest.raises(ValueError) as direct_exc:
        UTC_DATETIME_6.process_bind_param(naive_value, dialect)
    assert direct_exc.type is ValueError
    assert str(direct_exc.value) == naive_message
    assert UTC_DATETIME_6.process_bind_param(None, dialect) is None
    assert UTC_DATETIME_6.process_result_value(None, dialect) is None

    created_in = datetime(2026, 12, 29, 12, 34, 56, 123456, tzinfo=timezone(timedelta(hours=5)))
    locked_in = datetime(
        2026, 12, 30, 0, 15, 0, 654321, tzinfo=timezone(timedelta(hours=-4), "EDT")
    )
    expected_created_utc = datetime(2026, 12, 29, 7, 34, 56, 123456, tzinfo=UTC)
    expected_locked_utc = datetime(2026, 12, 30, 4, 15, 0, 654321, tzinfo=UTC)
    expected_created_naive = expected_created_utc.replace(tzinfo=None)
    expected_locked_naive = expected_locked_utc.replace(tzinfo=None)

    try:
        with Session(db_engine) as session:
            session.add(
                Account(
                    type="staff",
                    public_id="01J00000000000000000000030",
                    email="utc6@example.com",
                    status="invited",
                    created_at=created_in,
                    updated_at=created_in,
                    locked_until=locked_in,
                )
            )
            session.commit()

        # Physical storage via raw SQL bypasses the TypeDecorator result processor.
        with db_engine.connect() as conn:
            raw_created, raw_locked = conn.execute(
                text("SELECT created_at, locked_until FROM accounts WHERE email = :email"),
                {"email": "utc6@example.com"},
            ).one()
        assert isinstance(raw_created, datetime) and raw_created.tzinfo is None
        assert raw_created == expected_created_naive
        assert isinstance(raw_locked, datetime) and raw_locked.tzinfo is None
        assert raw_locked == expected_locked_naive

        with Session(db_engine) as session:
            row = session.scalar(select(Account).where(Account.email == "utc6@example.com"))
            assert row is not None and row.locked_until is not None
            assert row.created_at.tzinfo is UTC and row.updated_at.tzinfo is UTC
            assert row.locked_until.tzinfo is UTC
            assert row.created_at == expected_created_utc
            assert row.locked_until == expected_locked_utc

            row.locked_until = None
            session.commit()

        with Session(db_engine) as session:
            row = session.scalar(select(Account).where(Account.email == "utc6@example.com"))
            assert row is not None and row.locked_until is None
            row.locked_until = naive_value
            with pytest.raises(StatementError) as orm_exc:
                session.commit()
            assert orm_exc.type is StatementError
            assert type(orm_exc.value.orig) is ValueError
            assert str(orm_exc.value.orig) == naive_message
            session.rollback()

        with Session(db_engine) as session:
            row = session.scalar(select(Account).where(Account.email == "utc6@example.com"))
            assert row is not None and row.locked_until is None
            assert row.created_at == expected_created_utc
    finally:
        _cleanup(db_engine)


def test_disable_account_consumes_all_unused_auth_tokens(
    migrated_test_db: None, db_engine: Engine, crypto: Crypto
) -> None:
    _cleanup(db_engine)
    now = datetime(2026, 12, 29, 11, 0, 0, 424242, tzinfo=UTC)
    prior_used = now - timedelta(hours=3)
    prior_revoked = now - timedelta(hours=2)
    hashes = {
        "invite_unused": hash_token("disable-invite-unused"),
        "reset_unused": hash_token("disable-reset-unused"),
        "invite_used": hash_token("disable-invite-used"),
        "other_account": hash_token("other-account-unused"),
    }

    try:
        with Session(db_engine) as session:
            account = Account(
                type="staff",
                public_id="01J00000000000000000000040",
                email="disable-tokens@example.com",
                status="active",
            )
            other = Account(
                type="staff",
                public_id="01J00000000000000000000041",
                email="other-tokens@example.com",
                status="active",
            )
            session.add_all([account, other])
            session.flush()
            target_account_id = account.id
            other_account_id = other.id
            session.add_all(
                [
                    AccountSession(
                        account_id=target_account_id,
                        token_hash=hash_token("disable-sess-1"),
                        last_seen_at=now - timedelta(minutes=5),
                        expires_at=now + timedelta(hours=12),
                    ),
                    AccountSession(
                        account_id=target_account_id,
                        token_hash=hash_token("disable-sess-2"),
                        last_seen_at=now - timedelta(minutes=5),
                        expires_at=now + timedelta(hours=12),
                    ),
                    AccountSession(
                        account_id=target_account_id,
                        token_hash=hash_token("disable-sess-revoked"),
                        last_seen_at=prior_revoked - timedelta(minutes=5),
                        expires_at=now + timedelta(hours=12),
                        revoked_at=prior_revoked,
                    ),
                    AuthToken(
                        account_id=target_account_id,
                        purpose="invite",
                        token_hash=hashes["invite_unused"],
                        created_at=now - timedelta(hours=1),
                        expires_at=now + timedelta(hours=47),
                    ),
                    AuthToken(
                        account_id=target_account_id,
                        purpose="reset",
                        token_hash=hashes["reset_unused"],
                        created_at=now - timedelta(minutes=30),
                        expires_at=now + timedelta(hours=1),
                    ),
                    AuthToken(
                        account_id=target_account_id,
                        purpose="invite",
                        token_hash=hashes["invite_used"],
                        created_at=prior_used - timedelta(hours=1),
                        expires_at=prior_used + timedelta(hours=48),
                        used_at=prior_used,
                    ),
                    AuthToken(
                        account_id=other_account_id,
                        purpose="invite",
                        token_hash=hashes["other_account"],
                        created_at=now - timedelta(hours=1),
                        expires_at=now + timedelta(hours=47),
                    ),
                ]
            )
            session.commit()

        with Session(db_engine) as session:
            service = IdentityService(session, crypto, "http://localhost:3000", now=lambda: now)
            assert service.disable_account("unknown@example.com") == 0
            assert service.disable_account("  Disable-Tokens@Example.com ") == 2
            session.commit()

        with Session(db_engine) as session:
            target = session.get(Account, target_account_id)
            other_row = session.get(Account, other_account_id)
            assert target is not None and other_row is not None
            assert target.status == "disabled" and target.updated_at == now
            assert other_row.status == "active"

            sessions = session.scalars(
                select(AccountSession).where(AccountSession.account_id == target_account_id)
            ).all()
            assert len(sessions) == 3
            revoked_by_hash = {row.token_hash: row.revoked_at for row in sessions}
            assert revoked_by_hash == {
                hash_token("disable-sess-1"): now,
                hash_token("disable-sess-2"): now,
                hash_token("disable-sess-revoked"): prior_revoked,
            }

            target_auth = session.scalars(
                select(AuthToken).where(AuthToken.account_id == target_account_id)
            ).all()
            assert len(target_auth) == 3
            used_by_hash = {row.token_hash: row.used_at for row in target_auth}
            assert used_by_hash == {
                hashes["invite_unused"]: now,
                hashes["reset_unused"]: now,
                hashes["invite_used"]: prior_used,
            }
            for row in target_auth:
                assert row.used_at is not None and row.used_at.tzinfo is UTC

            other_auth = session.scalars(
                select(AuthToken).where(AuthToken.account_id == other_account_id)
            ).all()
            assert len(other_auth) == 1
            assert other_auth[0].used_at is None
    finally:
        _cleanup(db_engine)


def test_publish_outbox_task_uses_local_adapter_only_in_local_env(
    migrated_test_db: None,
    db_engine: Engine,
    crypto: Crypto,
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _cleanup(db_engine)
    try:
        with Session(db_engine) as session:
            enqueue_event(
                session,
                STAFF_INVITE_EVENT,
                {
                    "to": "worker-env@example.com",
                    "subject": "Worker env check",
                    "body": "token=worker-env-secret",
                },
                crypto,
            )
            session.commit()

        with Session(db_engine) as session:
            before = session.scalar(select(OutboxEvent))
            assert before is not None
            before_id = before.id
            original_payload = before.encrypted_payload
            original_updated_at = before.updated_at
            assert before.attempts == 0 and original_payload is not None

        def _forbidden(*_args: Any, **_kwargs: Any) -> None:
            raise AssertionError("non-local publish task reached adapter, DB engine, or outbox")

        def _run_publish_task(app_settings: Settings) -> Any:
            # Run this specific app's task proxy so multiple apps in one test process
            # never share Celery's global task registry entry.
            app = create_celery_app(app_settings)
            proxies = [proxy for proxy in app._pending if proxy.name == "mediflow.publish_outbox"]
            assert len(proxies) == 1
            return proxies[0].run()

        for env_name in ("test", "staging", "production"):
            non_local = settings.model_copy(update={"app_env": env_name})
            monkeypatch.setattr(worker_module, "LocalEmailAdapter", _forbidden)
            monkeypatch.setattr(worker_module, "create_db_engine", _forbidden)
            monkeypatch.setattr(worker_module, "publish_pending", _forbidden)
            with pytest.raises(RuntimeError) as exc_info:
                _run_publish_task(non_local)
            assert exc_info.type is RuntimeError
            assert str(exc_info.value) == (
                "Outbox publishing via LocalEmailAdapter is only allowed when app_env is 'local'"
            )
            monkeypatch.undo()

            with Session(db_engine) as session:
                row = session.get(OutboxEvent, before_id)
                assert row is not None
                assert row.attempts == 0
                assert row.published_at is None and row.failed_at is None
                assert row.encrypted_payload == original_payload
                assert row.updated_at == original_updated_at

        local_dir = tmp_path / ".outbox"
        monkeypatch.setattr(worker_module, "DEFAULT_OUTBOX_DIR", local_dir)
        result = _run_publish_task(settings.model_copy(update={"app_env": "local"}))
        assert result == {"published": 1, "retried": 0, "failed": 0}
        files = list(local_dir.glob("*.json"))
        assert len(files) == 1
        sent = json.loads(files[0].read_text(encoding="utf-8"))
        assert sent["to"] == "worker-env@example.com"
        assert "token=worker-env-secret" in sent["body"]
        with Session(db_engine) as session:
            row = session.get(OutboxEvent, before_id)
            assert row is not None and row.attempts == 1
            assert row.published_at is not None and row.failed_at is None
            assert row.encrypted_payload is None
    finally:
        _cleanup(db_engine)


def test_publish_pending_expires_stale_max_attempt_rows_before_claiming(
    migrated_test_db: None, db_engine: Engine, crypto: Crypto
) -> None:
    _cleanup(db_engine)
    now = utc_now()
    old_ts = now - timedelta(minutes=10)
    recent_ts = now - timedelta(minutes=1)
    published_ts = now - timedelta(minutes=15)
    failed_ts = now - timedelta(minutes=20)
    untouched_ciphertext = crypto.encrypt("untouched-ciphertext")

    def _payload(label: str) -> str:
        return crypto.encrypt(
            json.dumps(
                {"to": f"{label}@example.com", "subject": label, "body": f"body-{label}"},
                separators=(",", ":"),
            )
        )

    try:
        rows_to_add = {
            "stale_max": OutboxEvent(
                type=STAFF_INVITE_EVENT,
                encrypted_payload=_payload("stale-max"),
                attempts=MAX_ATTEMPTS,
                created_at=old_ts,
                updated_at=old_ts,
            ),
            "stale_over": OutboxEvent(
                type=STAFF_INVITE_EVENT,
                encrypted_payload=_payload("stale-over"),
                attempts=MAX_ATTEMPTS + 2,
                created_at=old_ts,
                updated_at=old_ts,
            ),
            "recent_max": OutboxEvent(
                type=STAFF_INVITE_EVENT,
                encrypted_payload=_payload("recent-max"),
                attempts=MAX_ATTEMPTS,
                created_at=recent_ts,
                updated_at=recent_ts,
            ),
            "stale_below": OutboxEvent(
                type=STAFF_INVITE_EVENT,
                encrypted_payload=_payload("stale-below"),
                attempts=MAX_ATTEMPTS - 1,
                created_at=old_ts,
                updated_at=old_ts,
            ),
            "already_published": OutboxEvent(
                type=STAFF_INVITE_EVENT,
                encrypted_payload=untouched_ciphertext,
                attempts=MAX_ATTEMPTS,
                published_at=published_ts,
                created_at=old_ts,
                updated_at=old_ts,
            ),
            "already_failed": OutboxEvent(
                type=STAFF_INVITE_EVENT,
                encrypted_payload=untouched_ciphertext,
                attempts=MAX_ATTEMPTS,
                failed_at=failed_ts,
                created_at=old_ts,
                updated_at=old_ts,
            ),
        }
        with Session(db_engine) as session:
            session.add_all(list(rows_to_add.values()))
            session.flush()
            ids = {key: row.id for key, row in rows_to_add.items()}
            session.commit()

        adapter = FailingEmailAdapter(failures=0)
        report = publish_pending(db_engine, adapter, crypto)
        assert report == PublishReport(published=1, retried=0, failed=2)
        assert len(adapter.sent) == 1
        assert adapter.sent[0].subject == "stale-below"
        assert adapter.sent[0].to == "stale-below@example.com"

        with Session(db_engine) as session:
            all_rows = session.scalars(select(OutboxEvent)).all()
            assert len(all_rows) == 6
            by_key = {key: session.get(OutboxEvent, row_id) for key, row_id in ids.items()}
            for row in by_key.values():
                assert row is not None

            stale_max = by_key["stale_max"]
            assert stale_max is not None
            assert stale_max.failed_at is not None and stale_max.failed_at.tzinfo is UTC
            assert stale_max.published_at is None
            assert stale_max.encrypted_payload is None
            assert stale_max.attempts == MAX_ATTEMPTS
            assert stale_max.updated_at > old_ts

            stale_over = by_key["stale_over"]
            assert stale_over is not None
            assert stale_over.failed_at is not None
            assert stale_over.published_at is None
            assert stale_over.encrypted_payload is None
            assert stale_over.attempts == MAX_ATTEMPTS + 2

            recent_max = by_key["recent_max"]
            assert recent_max is not None
            assert recent_max.failed_at is None and recent_max.published_at is None
            assert recent_max.encrypted_payload is not None
            assert recent_max.attempts == MAX_ATTEMPTS
            assert recent_max.updated_at == recent_ts

            stale_below = by_key["stale_below"]
            assert stale_below is not None
            assert stale_below.published_at is not None and stale_below.failed_at is None
            assert stale_below.encrypted_payload is None
            assert stale_below.attempts == MAX_ATTEMPTS

            published_row = by_key["already_published"]
            assert published_row is not None
            assert published_row.published_at == published_ts
            assert published_row.failed_at is None
            assert published_row.encrypted_payload == untouched_ciphertext

            failed_row = by_key["already_failed"]
            assert failed_row is not None
            assert failed_row.failed_at == failed_ts
            assert failed_row.published_at is None
            assert failed_row.encrypted_payload == untouched_ciphertext
    finally:
        _cleanup(db_engine)
