"""Integration tests for staff password reset (IAM-06, SEC-03, SEC-04, SEC-07)."""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from io import StringIO
from typing import Any

import pyotp
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from redis import Redis
from sqlalchemy import Engine, event, insert, select, text
from sqlalchemy.orm import Session as OrmSession
from starlette.types import ASGIApp, Receive, Scope, Send

from mediflow.core.base import utc_now
from mediflow.core.config import Settings
from mediflow.core.email import EmailAdapter, EmailMessage
from mediflow.core.errors import (
    InvalidCredentials,
    PermissionDenied,
    RateLimited,
    ServiceUnavailable,
    SessionExpired,
    ValidationFailed,
)
from mediflow.core.logging import JsonFormatter, RedactingFilter, configure_logging
from mediflow.core.security import (
    Crypto,
    hash_password,
    hash_token,
    new_random_token,
    new_recovery_code,
    verify_password,
)
from mediflow.core.ulid import new_ulid
from mediflow.main import create_app
from mediflow.modules.identity.models import (
    Account,
    AuthToken,
    MfaDevice,
    OutboxEvent,
    RecoveryCode,
)
from mediflow.modules.identity.models import Session as AccountSession
from mediflow.modules.identity.onboarding import INVALID_LINK_MESSAGE
from mediflow.modules.identity.outbox import (
    STAFF_PASSWORD_RESET_EVENT,
    publish_pending,
)
from mediflow.modules.identity.password_reset import RESET_TOKEN_TTL_MINUTES
from mediflow.modules.identity.passwords import (
    BREACHED_PASSWORD_MESSAGE,
    PASSWORD_LENGTH_MESSAGE,
    BreachChecker,
)
from mediflow.modules.identity.router import get_breach_checker
from mediflow.modules.identity.sessions import SESSION_COOKIE_NAME

pytestmark = pytest.mark.integration

REQUEST_URL = "/api/v1/auth/password-reset/request"
CONFIRM_URL = "/api/v1/auth/password-reset/confirm"
SIGN_IN_URL = "/api/v1/auth/sign-in"
ME_URL = "/api/v1/auth/me"
_OLD_PASSWORD = "OldStaffPassword-12345"
_NEW_PASSWORD = "NewStaffPassword-67890"
_OLD_HASH = hash_password(_OLD_PASSWORD)
_TABLES = (
    "outbox_events",
    "sessions",
    "recovery_codes",
    "mfa_devices",
    "auth_tokens",
    "accounts",
)
VF, RL, PD, SE, IC, SU = (
    ValidationFailed.code,
    RateLimited.code,
    PermissionDenied.code,
    SessionExpired.code,
    InvalidCredentials.code,
    ServiceUnavailable.code,
)


class FakeBreachChecker(BreachChecker):
    def __init__(self) -> None:
        self.breached = False
        self.unavailable = False
        self.calls = 0
        self.on_check: Callable[[], None] | None = None

    def is_breached(self, password: str) -> bool:
        self.calls += 1
        if self.on_check is not None:
            self.on_check()
        if self.unavailable:
            raise ServiceUnavailable()
        return self.breached


class _RecordingAdapter(EmailAdapter):
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


class _ClientIpMiddleware:
    def __init__(self, app: ASGIApp, current_ip: dict[str, str]) -> None:
        self.app = app
        self._current_ip = current_ip

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            mutable_scope = dict(scope)
            mutable_scope["client"] = (self._current_ip["host"], 50000)
            await self.app(mutable_scope, receive, send)
            return
        await self.app(scope, receive, send)


@dataclass(frozen=True, slots=True)
class _Seeded:
    account_id: int
    email: str
    secret: str
    totp: pyotp.TOTP
    recovery: str


@dataclass
class _Env:
    app: FastAPI
    client: TestClient
    breach: FakeBreachChecker
    current_ip: dict[str, str]
    settings: Settings
    crypto: Crypto
    db_engine: Engine
    redis: Redis
    seen_ips: list[str] = field(default_factory=list)

    def switch_ip(self, ip: str) -> None:
        self.current_ip["host"] = ip
        if ip not in self.seen_ips:
            self.seen_ips.append(ip)


def _clean_redis(redis_client: Redis, ips: list[str]) -> None:
    keys: list[str] = []
    for ip in ips:
        for bucket in ("password_reset_request", "password_reset_confirm"):
            keys.append(f"mediflow:rate_limit:{bucket}:{ip}")
    for pattern in (
        "mediflow:rate_limit:password_reset_email:*",
        "mediflow:rate_limit:sign_in:*",
        "mediflow:sign_in:unknown_lockout:*",
    ):
        keys.extend(redis_client.scan_iter(pattern))
    if keys:
        redis_client.delete(*keys)


def _cleanup_db(db_engine: Engine) -> None:
    with db_engine.begin() as conn:
        for table in _TABLES:
            conn.execute(text(f"DELETE FROM {table}"))


@pytest.fixture
def env(
    migrated_test_db: None,
    settings: Settings,
    db_engine: Engine,
    crypto: Crypto,
    redis_client: Redis,
) -> Iterator[_Env]:
    _cleanup_db(db_engine)
    ip = f"198.51.100.{secrets.randbelow(250) + 1}"
    current_ip = {"host": ip}
    app = create_app(settings)
    fake_breach = FakeBreachChecker()
    app.dependency_overrides[get_breach_checker] = lambda: fake_breach
    seen_ips = [ip]
    try:
        with TestClient(
            _ClientIpMiddleware(app, current_ip),
            base_url="https://testserver",
            raise_server_exceptions=False,
        ) as client:
            e = _Env(
                app, client, fake_breach, current_ip, settings, crypto, db_engine, redis_client
            )
            e.seen_ips = seen_ips
            yield e
    finally:
        app.dependency_overrides.clear()
        _clean_redis(redis_client, seen_ips)
        _cleanup_db(db_engine)


def _post(
    env: _Env,
    url: str,
    payload: dict[str, Any],
    *,
    origin: str | None = None,
    omit_origin: bool = False,
) -> Response:
    headers: dict[str, str] = {}
    if not omit_origin:
        headers["Origin"] = origin if origin is not None else env.settings.app_origin
    resp: Response = env.client.post(url, json=payload, headers=headers)
    return resp


def _request_reset(env: _Env, email: str, **kw: Any) -> Response:
    return _post(env, REQUEST_URL, {"email": email}, **kw)


def _confirm(env: _Env, token: str, password: str = _NEW_PASSWORD, **kw: Any) -> Response:
    return _post(env, CONFIRM_URL, {"token": token, "password": password}, **kw)


def _seed_account(
    db_engine: Engine,
    crypto: Crypto,
    email: str,
    *,
    status: str = "active",
    kind: str = "staff",
) -> _Seeded:
    secret, recovery, now = pyotp.random_base32(), new_recovery_code(), utc_now()
    with OrmSession(db_engine) as s:
        account = Account(
            type=kind,
            public_id=new_ulid(),
            email=email,
            password_hash=_OLD_HASH,
            status=status,
        )
        s.add(account)
        s.flush()
        s.add(
            MfaDevice(
                account_id=account.id,
                encrypted_secret=crypto.encrypt(secret, associated_data=f"mfa:{account.id}"),
                confirmed_at=now,
            )
        )
        s.add(RecoveryCode(account_id=account.id, code_hash=crypto.hash_recovery_code(recovery)))
        s.commit()
        return _Seeded(account.id, email, secret, pyotp.TOTP(secret), recovery)


def _sql(db_engine: Engine, statement: str, **params: object) -> None:
    with db_engine.begin() as conn:
        conn.execute(text(statement), params)


def _code(totp: pyotp.TOTP) -> str:
    return totp.at(int(time.time()) // 30 * 30)


def _sign_in(env: _Env, email: str, password: str, code: str) -> Response:
    env.client.cookies.clear()
    return _post(env, SIGN_IN_URL, {"email": email, "password": password, "code": code})


def _tokens_from_outbox(env: _Env) -> list[tuple[str, str, str]]:
    """Return (event_type, to_email, reset_raw_token_or_empty) in outbox insertion order."""
    result: list[tuple[str, str, str]] = []
    with OrmSession(env.db_engine) as s:
        rows = s.scalars(select(OutboxEvent).order_by(OutboxEvent.id)).all()
        for row in rows:
            assert row.encrypted_payload is not None
            payload = json.loads(env.crypto.decrypt(row.encrypted_payload))
            token = ""
            if row.type == STAFF_PASSWORD_RESET_EVENT:
                link = payload["body"].rsplit(" ", 1)[-1]
                expected_prefix = f"{env.settings.app_origin}/staff/reset-password?token="
                assert link.startswith(expected_prefix)
                token = link[len(expected_prefix) :]
            result.append((row.type, payload["to"], token))
    return result


def _assert_ok_empty(resp: Response) -> None:
    assert resp.status_code == 200 and resp.json() == {}
    assert resp.headers.get("cache-control") == "no-store"
    assert SESSION_COOKIE_NAME not in resp.headers.get("set-cookie", "")


def _assert_error(resp: Response, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status and resp.headers.get("cache-control") == "no-store"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code and body["request_id"]
    assert "traceback" not in resp.text.lower()
    return body


def _assert_invalid_token(resp: Response) -> None:
    body = _assert_error(resp, 422, VF)
    assert body["message"] == ValidationFailed.message
    assert INVALID_LINK_MESSAGE == "This link is invalid or expired."
    assert body["fields"] == {"token": INVALID_LINK_MESSAGE}
    assert set(body) == {"code", "message", "request_id", "fields"}


def test_request_only_active_staff_gets_token_and_uniform_200(env: _Env) -> None:
    active = _seed_account(env.db_engine, env.crypto, "active-staff@example.test")
    others = [
        "nobody@example.test",
        _seed_account(env.db_engine, env.crypto, "invited@example.test", status="invited").email,
        _seed_account(env.db_engine, env.crypto, "disabled@example.test", status="disabled").email,
        _seed_account(env.db_engine, env.crypto, "patient@example.test", kind="patient").email,
    ]
    for email in others + [active.email, "  ACTIVE-STAFF@Example.Test  "]:
        _assert_ok_empty(_request_reset(env, email))

    entries = _tokens_from_outbox(env)
    assert len(entries) == 2  # both requests were the active staff account
    assert all(
        etype == STAFF_PASSWORD_RESET_EVENT and to == active.email for etype, to, _ in entries
    )
    with OrmSession(env.db_engine) as s:
        rows = s.scalars(select(AuthToken).where(AuthToken.purpose == "reset")).all()
        assert len(rows) == 2
        assert all(r.account_id == active.account_id and r.used_at is not None for r in rows[:-1])
        newest = rows[-1]
        assert newest.used_at is None and newest.token_hash == hash_token(entries[-1][2])
        assert newest.expires_at - newest.created_at == timedelta(minutes=RESET_TOKEN_TTL_MINUTES)
        # Non-active staff and patient accounts never created tokens or reset outbox rows.
        account_ids = {r.account_id for r in rows}
        assert account_ids == {active.account_id}


def test_confirm_single_use_expired_older_dead_and_uniform_error(env: _Env) -> None:
    active = _seed_account(env.db_engine, env.crypto, "single-use@example.test")
    _assert_ok_empty(_request_reset(env, active.email))
    older_token = _tokens_from_outbox(env)[0][2]
    _assert_ok_empty(_request_reset(env, active.email))
    newer_token = _tokens_from_outbox(env)[1][2]
    assert older_token != newer_token

    # Older link was consumed by the second request; newer link still works once.
    _assert_invalid_token(_confirm(env, older_token))

    # Build uniform invalid-token cases on separate accounts/tokens.
    expired_seed = _seed_account(env.db_engine, env.crypto, "expired@example.test")
    _assert_ok_empty(_request_reset(env, expired_seed.email))
    expired_token = _tokens_from_outbox(env)[-1][2]
    _sql(
        env.db_engine,
        "UPDATE auth_tokens SET expires_at = :p WHERE token_hash = :h",
        p=utc_now() - timedelta(seconds=1),
        h=hash_token(expired_token),
    )

    disabled_seed = _seed_account(env.db_engine, env.crypto, "will-disable@example.test")
    _assert_ok_empty(_request_reset(env, disabled_seed.email))
    disabled_token = _tokens_from_outbox(env)[-1][2]
    _sql(
        env.db_engine,
        "UPDATE accounts SET status = 'disabled' WHERE id = :i",
        i=disabled_seed.account_id,
    )

    patient = _seed_account(env.db_engine, env.crypto, "patient-tok@example.test", kind="patient")
    patient_token = new_random_token()
    with OrmSession(env.db_engine) as s:
        s.add(
            AuthToken(
                account_id=patient.account_id,
                purpose="reset",
                token_hash=hash_token(patient_token),
                created_at=utc_now(),
                expires_at=utc_now() + timedelta(minutes=30),
            )
        )
        s.commit()

    bodies = [
        _assert_error(_confirm(env, token), 422, VF)
        for token in (new_random_token(), older_token, expired_token, disabled_token, patient_token)
    ]
    for body in bodies:
        body_without_id = {k: v for k, v in body.items() if k != "request_id"}
        assert body_without_id == {
            "code": VF,
            "message": ValidationFailed.message,
            "fields": {"token": INVALID_LINK_MESSAGE},
        }

    # Failed attempts never burn the token or alter password/lock fields.
    _sql(env.db_engine, "UPDATE accounts SET failed_count = 3 WHERE id = :i", i=active.account_id)
    _assert_invalid_token(_confirm(env, older_token))
    _assert_ok_empty(_confirm(env, newer_token))
    _assert_invalid_token(_confirm(env, newer_token))  # single use: replay rejected

    with OrmSession(env.db_engine) as s:
        account = s.get(Account, active.account_id)
        assert account is not None
        assert verify_password(_NEW_PASSWORD, account.password_hash or "")
        assert not verify_password(_OLD_PASSWORD, account.password_hash or "")

    # Expired / disabled tokens stayed unused and never changed passwords.
    for email, tok in ((expired_seed.email, expired_token), (disabled_seed.email, disabled_token)):
        with OrmSession(env.db_engine) as s:
            row = s.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(tok)))
            acct = s.scalar(select(Account).where(Account.email == email))
            assert row is not None and row.used_at is None
            assert acct is not None and verify_password(_OLD_PASSWORD, acct.password_hash or "")


def test_reset_revokes_sessions_clears_lock_keeps_mfa_and_new_password_works(env: _Env) -> None:
    seeded = _seed_account(env.db_engine, env.crypto, "full-reset@example.test")
    # One real signed-in session plus a second stored session; both must be revoked.
    first_sign_in = _sign_in(env, seeded.email, _OLD_PASSWORD, _code(seeded.totp))
    assert first_sign_in.status_code == 200
    old_cookie = env.client.cookies.get(SESSION_COOKIE_NAME)
    assert old_cookie is not None
    _sql(env.db_engine, "UPDATE mfa_devices SET last_used_step = NULL")
    now = utc_now()
    with OrmSession(env.db_engine) as s:
        s.add(
            AccountSession(
                account_id=seeded.account_id,
                token_hash=hash_token("second-session"),
                last_seen_at=now,
                expires_at=now + timedelta(hours=12),
            )
        )
        s.commit()

    with OrmSession(env.db_engine) as s:
        mfa_before = [
            (m.encrypted_secret, m.confirmed_at) for m in s.scalars(select(MfaDevice)).all()
        ]
        rec_before = [(r.code_hash, r.used_at) for r in s.scalars(select(RecoveryCode)).all()]

    # Lock the account (5 failures, 15-min lock) and prove it blocks sign-in (429).
    _sql(
        env.db_engine,
        "UPDATE accounts SET failed_count = 5, locked_until = :u WHERE id = :i",
        u=now + timedelta(minutes=15),
        i=seeded.account_id,
    )
    _assert_error(_sign_in(env, seeded.email, _OLD_PASSWORD, _code(seeded.totp)), 429, RL)

    _assert_ok_empty(_request_reset(env, seeded.email))
    raw_token = _tokens_from_outbox(env)[0][2]
    _assert_ok_empty(_confirm(env, raw_token))

    with OrmSession(env.db_engine) as s:
        sessions = s.scalars(select(AccountSession)).all()
        assert len(sessions) == 2 and all(r.revoked_at is not None for r in sessions)
        account = s.get(Account, seeded.account_id)
        assert account is not None
        assert account.failed_count == 0 and account.locked_until is None
        assert verify_password(_NEW_PASSWORD, account.password_hash or "")
        mfa_after = [
            (m.encrypted_secret, m.confirmed_at) for m in s.scalars(select(MfaDevice)).all()
        ]
        rec_after = [(r.code_hash, r.used_at) for r in s.scalars(select(RecoveryCode)).all()]
        assert mfa_after == mfa_before and rec_after == rec_before

    # Old session cookie is rejected (revoked); no auto sign-in cookie was set by reset.
    env.client.cookies.set(SESSION_COOKIE_NAME, old_cookie, path="/")
    _assert_error(env.client.get(ME_URL), 401, SE)
    env.client.cookies.clear()
    _assert_error(env.client.get(ME_URL), 401, SE)

    # Old password fails with 401 (not 429: lock cleared); new password + TOTP signs in.
    _assert_error(_sign_in(env, seeded.email, _OLD_PASSWORD, _code(seeded.totp)), 401, IC)
    ok = _sign_in(env, seeded.email, _NEW_PASSWORD, _code(seeded.totp))
    assert ok.status_code == 200 and ok.json()["email"] == seeded.email

    # Recovery codes are unchanged and still work after password reset.
    _sql(env.db_engine, "UPDATE mfa_devices SET last_used_step = NULL")
    env.client.cookies.clear()
    rec_login = _post(
        env,
        SIGN_IN_URL,
        {"email": seeded.email, "password": _NEW_PASSWORD, "recovery_code": seeded.recovery},
    )
    assert rec_login.status_code == 200


def test_confirm_revokes_concurrently_created_session_and_tokens(env: _Env) -> None:
    """Rows committed on a second DB connection after confirm_reset reads the account
    must still be revoked/consumed despite MySQL REPEATABLE READ snapshot reads."""
    seeded = _seed_account(env.db_engine, env.crypto, "concurrent-reset@example.test")
    _assert_ok_empty(_request_reset(env, seeded.email))
    raw_token = _tokens_from_outbox(env)[0][2]

    app_engine: Engine = env.app.state.db_engine
    assert app_engine is not env.db_engine  # separate engines -> separate DB connections

    prior_sql: list[str] = []
    concurrent_session_hashes: list[str] = []
    concurrent_token_hashes: list[str] = []

    def _on_after_cursor(_conn: object, _cursor: object, statement: str, *_args: object) -> None:
        if concurrent_session_hashes:
            return
        upper = statement.upper()
        if "FROM ACCOUNTS" not in upper or "FOR UPDATE" in upper:
            prior_sql.append(statement)
            return

        # Fires right after confirm_reset's non-locking SELECT of accounts.
        assert not any("sessions" in s.lower() for s in prior_sql), (
            "hook must run before confirm_reset queries sessions"
        )
        assert any("auth_tokens" in s.lower() and "FOR UPDATE" in s.upper() for s in prior_sql), (
            "hook must run after reset token row was locked"
        )

        now = utc_now()
        session_hash = hash_token(new_random_token())
        extra_token_hash = hash_token(new_random_token())
        with env.db_engine.begin() as conn:
            conn.execute(
                insert(AccountSession).values(
                    account_id=seeded.account_id,
                    token_hash=session_hash,
                    last_seen_at=now,
                    expires_at=now + timedelta(hours=12),
                    revoked_at=None,
                )
            )
            conn.execute(
                insert(AuthToken).values(
                    account_id=seeded.account_id,
                    purpose="reset",
                    token_hash=extra_token_hash,
                    expires_at=now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
                    used_at=None,
                )
            )
        concurrent_session_hashes.append(session_hash)
        concurrent_token_hashes.append(extra_token_hash)

    event.listen(app_engine, "after_cursor_execute", _on_after_cursor)
    try:
        _assert_ok_empty(_confirm(env, raw_token))
    finally:
        event.remove(app_engine, "after_cursor_execute", _on_after_cursor)

    assert len(concurrent_session_hashes) == 1, "concurrent insert hook did not fire once"

    with OrmSession(env.db_engine) as s:
        concurrent_session = s.scalar(
            select(AccountSession).where(AccountSession.token_hash == concurrent_session_hashes[0])
        )
        concurrent_token = s.scalar(
            select(AuthToken).where(AuthToken.token_hash == concurrent_token_hashes[0])
        )
        all_sessions = s.scalars(
            select(AccountSession).where(AccountSession.account_id == seeded.account_id)
        ).all()
        unused_reset_tokens = s.scalars(
            select(AuthToken).where(
                AuthToken.account_id == seeded.account_id,
                AuthToken.purpose == "reset",
                AuthToken.used_at.is_(None),
            )
        ).all()

    assert concurrent_session is not None and concurrent_session.revoked_at is not None, (
        "concurrently created session survived password reset"
    )
    assert all(row.revoked_at is not None for row in all_sessions)
    assert concurrent_token is not None and concurrent_token.used_at is not None, (
        "concurrently created reset token stayed unused after password reset"
    )
    assert unused_reset_tokens == []


def test_password_policy_breach_and_hibp_down_run_before_any_sql(env: _Env) -> None:
    seeded = _seed_account(env.db_engine, env.crypto, "policy@example.test")
    _assert_ok_empty(_request_reset(env, seeded.email))
    raw_token = _tokens_from_outbox(env)[0][2]

    app_engine: Engine = env.app.state.db_engine
    executed_sql: list[str] = []

    def _on_sql(*_args: object) -> None:
        executed_sql.append("sql")

    executed_before_breach: list[int] = []
    env.breach.on_check = lambda: executed_before_breach.append(len(executed_sql))
    event.listen(app_engine, "before_cursor_execute", _on_sql)
    try:
        short = _confirm(env, raw_token, password="short")
        assert short.status_code == 422
        assert _assert_error(short, 422, VF)["fields"] == {"password": PASSWORD_LENGTH_MESSAGE}
        long = _confirm(env, raw_token, password="P" * 129)  # schema allows 256; policy max is 128
        assert _assert_error(long, 422, VF)["fields"] == {"password": PASSWORD_LENGTH_MESSAGE}
        assert env.breach.calls == 0  # length failure skips breach check

        env.breach.breached = True
        breached = _assert_error(_confirm(env, raw_token), 422, VF)
        assert breached["fields"] == {"password": BREACHED_PASSWORD_MESSAGE}
        assert executed_before_breach == [0]  # zero SQL executed before breach check

        env.breach.breached = False
        env.breach.unavailable = True
        _assert_error(_confirm(env, raw_token), 503, SU)
        assert executed_sql == []  # zero SQL ran across all four rejected attempts
    finally:
        env.breach.on_check = None
        event.remove(app_engine, "before_cursor_execute", _on_sql)

    # Token was never consumed and password unchanged by rejected attempts.
    with OrmSession(env.db_engine) as s:
        row = s.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(raw_token)))
        account = s.get(Account, seeded.account_id)
        assert row is not None and row.used_at is None
        assert account is not None and verify_password(_OLD_PASSWORD, account.password_hash or "")
    env.breach.unavailable = False
    _assert_ok_empty(_confirm(env, raw_token))  # token still usable afterwards


def test_per_email_rate_limit_3_per_15_min_applies_to_unknown_too(
    env: _Env, redis_client: Redis
) -> None:
    a = _seed_account(env.db_engine, env.crypto, "limit-a@example.test")
    b = _seed_account(env.db_engine, env.crypto, "limit-b@example.test")
    for variant in (a.email, a.email.upper(), f"  {a.email}  "):
        _assert_ok_empty(_request_reset(env, variant))
    with OrmSession(env.db_engine) as s:
        assert len(s.scalars(select(AuthToken)).all()) == 3

    for _ in range(2):  # 4th and 5th requests over per-email limit
        _assert_ok_empty(_request_reset(env, a.email))
    with OrmSession(env.db_engine) as s:
        assert len(s.scalars(select(AuthToken)).all()) == 3  # nothing new created
    assert len(_tokens_from_outbox(env)) == 3  # nothing new emailed

    digest = hashlib.sha256(a.email.encode()).hexdigest()
    key = f"mediflow:rate_limit:password_reset_email:{digest}"
    assert int(redis_client.get(key) or 0) >= 5 and "limit-a" not in key
    assert 0 < redis_client.ttl(key) <= 900

    # A different active staff email is unaffected; unknown email gets counted too.
    _assert_ok_empty(_request_reset(env, b.email))
    unknown = "unknown-per-email@example.test"
    ukey = (
        f"mediflow:rate_limit:password_reset_email:{hashlib.sha256(unknown.encode()).hexdigest()}"
    )
    for expected in (1, 2, 3, 4):
        _assert_ok_empty(_request_reset(env, unknown))
        assert int(redis_client.get(ukey) or 0) == expected
    with OrmSession(env.db_engine) as s:
        assert len(s.scalars(select(AuthToken)).all()) == 4  # only b's extra token added


def test_ip_rate_limits_and_origin_and_schema_guards(env: _Env) -> None:
    seeded = _seed_account(env.db_engine, env.crypto, "origin-ip@example.test")
    for kwargs in ({"omit_origin": True}, {"origin": "https://evil.example"}, {"origin": "null"}):
        _assert_error(_request_reset(env, seeded.email, **kwargs), 403, PD)
        _assert_error(_confirm(env, "some-token", **kwargs), 403, PD)
    assert _tokens_from_outbox(env) == []  # Origin 403 never enqueues email

    # Confirm IP limit: 10/15 min -> 11th is 429 (per-email limit does not apply to confirm).
    for _ in range(10):
        _assert_error(_confirm(env, "nonexistent-token"), 422, VF)
    _assert_error(_confirm(env, "nonexistent-token"), 429, RL)

    # Request IP limit: 10/15 min; over limit still 200 {} and sends nothing.
    env.switch_ip("203.0.113.200")
    for i in range(10):
        _assert_ok_empty(_request_reset(env, f"ip-probe-{i}@example.test"))
    _assert_ok_empty(_request_reset(env, seeded.email))  # 11th: over IP limit, sends nothing
    assert _tokens_from_outbox(env) == []
    env.switch_ip("203.0.113.201")
    _assert_ok_empty(_request_reset(env, seeded.email))  # fresh IP gets a token
    assert len(_tokens_from_outbox(env)) == 1
    raw_token = _tokens_from_outbox(env)[0][2]
    _assert_error(_confirm(env, raw_token, origin="https://evil.example"), 403, PD)

    # Schema: extra="forbid" and max_length on every field; secrets never echoed.
    secret_extra = "echo-me-never-123"
    schema_responses = [
        _post(env, REQUEST_URL, {"email": seeded.email, "extra": secret_extra}),
        _post(env, REQUEST_URL, {"email": "a" * 255}),
        _post(env, REQUEST_URL, {}),
        _post(env, CONFIRM_URL, {"token": raw_token, "password": _NEW_PASSWORD, "x": secret_extra}),
        _post(env, CONFIRM_URL, {"token": "t" * 129, "password": _NEW_PASSWORD}),
        _post(env, CONFIRM_URL, {"token": raw_token, "password": "p" * 257}),
        _post(env, CONFIRM_URL, {"password": _NEW_PASSWORD}),
    ]
    for resp in schema_responses:
        _assert_error(resp, 422, VF)
        assert secret_extra not in resp.text


def test_raw_tokens_and_passwords_never_in_db_and_outbox_publishes(env: _Env) -> None:
    seeded = _seed_account(env.db_engine, env.crypto, "secret-check@example.test")
    log_stream = StringIO()
    configure_logging("INFO")
    handler = logging.StreamHandler(log_stream)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        _assert_ok_empty(_request_reset(env, seeded.email))
        _assert_ok_empty(_request_reset(env, seeded.email))
        entries = _tokens_from_outbox(env)
        older_token, newer_token = entries[0][2], entries[1][2]
        _assert_ok_empty(_confirm(env, newer_token, password=_NEW_PASSWORD))
    finally:
        root.removeHandler(handler)
        handler.close()

    all_strings: list[str] = []
    with env.db_engine.connect() as conn:
        for table in _TABLES:
            for row in conn.exec_driver_sql(f"SELECT * FROM {table}"):
                all_strings.extend(v for v in row if isinstance(v, str))
    for secret_value in (older_token, newer_token, _NEW_PASSWORD, _OLD_PASSWORD):
        assert all(secret_value not in s for s in all_strings)
        assert secret_value not in log_stream.getvalue()
    assert hash_token(newer_token) in all_strings and hash_token(older_token) in all_strings

    adapter = _RecordingAdapter()
    report = publish_pending(env.db_engine, adapter, env.crypto)
    assert report.published == 3 and report.failed == 0
    assert len(adapter.sent) == 3
    reset_emails = [m for m in adapter.sent if "reset-password?token=" in m.body]
    changed_emails = [m for m in adapter.sent if "reset-password?token=" not in m.body]
    assert len(reset_emails) == 2 and len(changed_emails) == 1
    assert all(m.to == seeded.email for m in adapter.sent)
    assert older_token in reset_emails[0].body and newer_token in reset_emails[1].body
    for secret_value in (older_token, newer_token, _NEW_PASSWORD):
        assert all(secret_value not in m.body for m in changed_emails)
    with OrmSession(env.db_engine) as s:
        for event_row in s.scalars(select(OutboxEvent)).all():
            assert event_row.published_at is not None and event_row.encrypted_payload is None
