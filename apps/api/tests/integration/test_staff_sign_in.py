"""Strict integration tests for staff sign-in and sessions (IAM-02, IAM-04, IAM-05, IAM-09)."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import pyotp
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from redis import Redis
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session as OrmSession

from mediflow.core.base import utc_now
from mediflow.core.config import Settings
from mediflow.core.email import EmailAdapter, EmailMessage
from mediflow.core.errors import InvalidCredentials, RateLimited, SessionExpired, ValidationFailed
from mediflow.core.security import (
    Crypto,
    hash_password,
    hash_token,
    new_recovery_code,
    verify_password,
)
from mediflow.core.ulid import new_ulid
from mediflow.main import create_app
from mediflow.modules.identity.auth import MAX_FAILED_ATTEMPTS
from mediflow.modules.identity.models import Account, MfaDevice, OutboxEvent, RecoveryCode
from mediflow.modules.identity.models import Session as AccountSession
from mediflow.modules.identity.outbox import STAFF_LOCKOUT_ALERT_EVENT, publish_pending
from mediflow.modules.identity.service import IdentityService
from mediflow.modules.identity.sessions import SESSION_COOKIE_NAME

pytestmark = pytest.mark.integration
IC, RL, SE, VF = (
    InvalidCredentials.code,
    RateLimited.code,
    SessionExpired.code,
    ValidationFailed.code,
)
SIGN_IN_URL, ME_URL, SIGN_OUT_URL = (
    "/api/v1/auth/sign-in",
    "/api/v1/auth/me",
    "/api/v1/auth/sign-out",
)
_PASSWORD = "StaffSignInTest-Password-123"
_PASSWORD_HASH = hash_password(_PASSWORD)
_CHILD_TABLES = ("outbox_events", "sessions", "recovery_codes", "mfa_devices", "auth_tokens")


@dataclass(frozen=True, slots=True)
class _Seeded:
    account_id: int
    email: str
    totp: pyotp.TOTP
    recovery: str


class _RecordingAdapter(EmailAdapter):
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


def _cleanup(db_engine: Engine, redis_client: Redis) -> None:
    with db_engine.begin() as conn:
        for table in (*_CHILD_TABLES, "accounts"):
            conn.execute(text(f"DELETE FROM {table}"))
    for pattern in ("mediflow:rate_limit:sign_in:*", "mediflow:sign_in:unknown_lockout:*"):
        if keys := list(redis_client.scan_iter(pattern)):
            redis_client.delete(*keys)


@pytest.fixture
def client(
    migrated_test_db: None, settings: Settings, db_engine: Engine, redis_client: Redis
) -> Iterator[TestClient]:
    _cleanup(db_engine, redis_client)
    app = create_app(settings)
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as c:
        c.headers["Origin"] = settings.app_origin
        yield c
    _cleanup(db_engine, redis_client)


def _seed(
    db_engine: Engine, crypto: Crypto, *, status: str = "active", kind: str = "staff"
) -> _Seeded:
    secret, recovery, now = pyotp.random_base32(), new_recovery_code(), utc_now()
    email = f"{status}-{kind}@example.test"
    with OrmSession(db_engine) as s:
        account = Account(
            type=kind,
            public_id=new_ulid(),
            email=email,
            password_hash=_PASSWORD_HASH,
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
        return _Seeded(account.id, email, pyotp.TOTP(secret), recovery)


def _code(totp: pyotp.TOTP, offset: int = 0) -> str:
    return totp.at(int(time.time()) // 30 * 30 + offset * 30)


def _bad_code(totp: pyotp.TOTP) -> str:
    base = int(time.time()) // 30 * 30
    valid = {totp.at(base + offset * 30) for offset in (-1, 0, 1)}
    return next(f"{n:06d}" for n in range(1_000_000) if f"{n:06d}" not in valid)


def _sign_in(
    client: TestClient,
    email: str,
    *,
    password: str = _PASSWORD,
    code: str | None = None,
    recovery: str | None = None,
    origin: str | None = None,
    extra_fields: dict[str, str] | None = None,
) -> Response:
    payload: dict[str, object] = {"email": email, "password": password, **(extra_fields or {})}
    if code is not None:
        payload["code"] = code
    if recovery is not None:
        payload["recovery_code"] = recovery
    headers = {"Origin": origin} if origin is not None else {}
    resp: Response = client.post(SIGN_IN_URL, json=payload, headers=headers)
    return resp


def _ok(client: TestClient, seeded: _Seeded, code: str | None = None) -> None:
    token = code if code is not None else _code(seeded.totp)
    assert _sign_in(client, seeded.email, code=token).status_code == 200


def _sql(db_engine: Engine, statement: str, **params: object) -> None:
    with db_engine.begin() as conn:
        conn.execute(text(statement), params)


def _assert_error(response: Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status and response.headers.get("cache-control") == "no-store"
    body: dict[str, Any] = response.json()
    assert body["code"] == code and body["request_id"]
    return body


def test_sign_in_success_totp_and_recovery_and_me(
    client: TestClient, db_engine: Engine, crypto: Crypto
) -> None:
    seeded = _seed(db_engine, crypto)
    for method in ("totp", "recovery"):
        client.cookies.clear()
        resp = (
            _sign_in(client, seeded.email, code=_code(seeded.totp))
            if method == "totp"
            else _sign_in(client, seeded.email, recovery=seeded.recovery)
        )
        assert resp.status_code == 200 and resp.headers["cache-control"] == "no-store"
        body, set_cookie = resp.json(), resp.headers["set-cookie"]
        assert body["email"] == seeded.email and isinstance(body["csrf_token"], str)
        for part in (SESSION_COOKIE_NAME, "HttpOnly", "Secure", "SameSite=lax", "Path=/"):
            assert part in set_cookie
        assert "Domain=" not in set_cookie
        raw_token = client.cookies.get(SESSION_COOKIE_NAME)
        assert raw_token and body["csrf_token"] != raw_token and raw_token not in resp.text
        with OrmSession(db_engine) as s:
            row = s.scalar(select(AccountSession).order_by(AccountSession.id.desc()))
            assert row is not None and row.token_hash == hash_token(raw_token)
            assert row.expires_at - row.created_at == timedelta(hours=12) and row.revoked_at is None
        me = client.get(ME_URL)
        assert me.status_code == 200 and me.headers["cache-control"] == "no-store"
        assert me.json() == {"email": seeded.email, "csrf_token": body["csrf_token"]}
    client.cookies.clear()
    _assert_error(_sign_in(client, seeded.email, recovery=seeded.recovery), 401, IC)


@pytest.mark.parametrize(
    "case",
    (
        "wrong_password wrong_totp wrong_recovery invited disabled patient "
        "both neither extra long_email long_password long_code long_recovery max_boundary"
    ).split(),
)
def test_wrong_credentials_and_schema_table(
    client: TestClient, db_engine: Engine, crypto: Crypto, case: str
) -> None:
    status = "invited" if case == "invited" else "disabled" if case == "disabled" else "active"
    seeded = _seed(
        db_engine, crypto, status=status, kind="patient" if case == "patient" else "staff"
    )
    good = _code(seeded.totp)
    payloads: dict[str, dict[str, Any]] = {
        "wrong_password": {"password": "Wrong-Password-999", "code": good},
        "wrong_totp": {"code": _bad_code(seeded.totp)},
        "wrong_recovery": {"recovery": "bad-recovery-code"},
        "both": {"code": good, "recovery": seeded.recovery},
        "neither": {},
        "extra": {"code": good, "extra_fields": {"extra": "echo-me-not"}},
        "long_email": {"code": good, "extra_fields": {"email": "a" * 255}},
        "long_password": {"password": "P" * 257, "code": good},
        "long_code": {"code": "1" * 7},
        "long_recovery": {"recovery": "A" * 65},
        "max_boundary": {
            "code": "123456",
            "password": "P" * 256,
            "extra_fields": {"email": "a" * 241 + "@example.test"},
        },
    }
    response = _sign_in(client, seeded.email, **payloads.get(case, {"code": good}))
    is_422 = case.startswith("long_") or case in ("both", "neither", "extra")
    body = _assert_error(response, 422 if is_422 else 401, VF if is_422 else IC)
    assert body["message"] == (ValidationFailed.message if is_422 else InvalidCredentials.message)
    assert _PASSWORD not in response.text and "echo-me-not" not in response.text
    assert seeded.email not in response.text and response.headers.get("set-cookie") is None
    with OrmSession(db_engine) as s:
        account = s.get(Account, seeded.account_id)
        expected_fails = 1 if case in ("wrong_password", "wrong_totp", "wrong_recovery") else 0
        assert account is not None and account.failed_count == expected_fails
        assert s.scalar(select(func.count(AccountSession.id))) == 0


def test_lockout_5th_failure_commits_alert_and_expiry(
    client: TestClient, db_engine: Engine, crypto: Crypto
) -> None:
    seeded = _seed(db_engine, crypto)
    locked_until: datetime | None = None
    for attempt in range(1, MAX_FAILED_ATTEMPTS + 1):
        before = utc_now()
        bad = _sign_in(client, seeded.email, password="Wrong-Password-999", code="123456")
        _assert_error(bad, 401, IC)
        with OrmSession(db_engine) as s:
            account = s.get(Account, seeded.account_id)
            assert account is not None and account.failed_count == attempt  # committed on 401
            assert (account.locked_until is not None) == (attempt == MAX_FAILED_ATTEMPTS)
            if attempt == MAX_FAILED_ATTEMPTS and account.locked_until is not None:
                assert before + timedelta(minutes=15) <= account.locked_until
                assert account.locked_until <= utc_now() + timedelta(minutes=15)
                locked_until = account.locked_until

    assert locked_until is not None
    with OrmSession(db_engine) as s:
        q = select(OutboxEvent).where(OutboxEvent.type == STAFF_LOCKOUT_ALERT_EVENT)
        assert len(s.scalars(q).all()) == 1

    body = _assert_error(_sign_in(client, seeded.email, code=_code(seeded.totp)), 429, RL)
    assert body["fields"] and datetime.fromisoformat(body["fields"]["retry_at"]) == locked_until
    adapter = _RecordingAdapter()
    assert publish_pending(db_engine, adapter, crypto).published == 1
    assert len(adapter.sent) == 1 and adapter.sent[0].to == seeded.email

    _sql(
        db_engine,
        "UPDATE accounts SET locked_until = :p WHERE id = :i",
        p=utc_now() - timedelta(seconds=1),
        i=seeded.account_id,
    )
    _ok(client, seeded)
    with OrmSession(db_engine) as s:
        account = s.get(Account, seeded.account_id)
        assert account is not None and account.failed_count == 0 and account.locked_until is None


def test_unknown_email_argon2_parity_and_redis_lockout(
    client: TestClient, redis_client: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def spy_verify(password: str, password_hash: str) -> bool:
        calls.append(password_hash)
        if len(calls) == MAX_FAILED_ATTEMPTS:
            digest = hashlib.sha256(unknown.encode("utf-8")).hexdigest()
            assert redis_client.hget(f"mediflow:sign_in:unknown_lockout:{digest}", "locked_until")
        return verify_password(password, password_hash)

    monkeypatch.setattr("mediflow.modules.identity.auth.verify_password", spy_verify)
    unknown, wrong_pw = "ghost-user@example.test", "Wrong-Password-999"
    first = _assert_error(_sign_in(client, unknown, password=wrong_pw, code="123456"), 401, IC)
    assert len(calls) == 1  # exactly one Argon2 verify for unknown email
    for _ in range(MAX_FAILED_ATTEMPTS - 1):
        resp = _sign_in(client, unknown, password=wrong_pw, code="123456")
        body = _assert_error(resp, 401, IC)
        assert body["message"] == first["message"]  # identical message parity
    assert len(calls) == MAX_FAILED_ATTEMPTS

    digest = hashlib.sha256(unknown.encode("utf-8")).hexdigest()
    keys = list(redis_client.scan_iter("mediflow:sign_in:unknown_lockout:*"))
    assert len(keys) == 1 and keys[0].endswith(digest) and "ghost-user" not in keys[0]
    key = f"mediflow:sign_in:unknown_lockout:{digest}"
    assert redis_client.ttl(key) > 15 * 60  # 30-day TTL, never decays before DB counter

    body = _assert_error(_sign_in(client, unknown, code="123456"), 429, RL)
    assert body["fields"] and "retry_at" in body["fields"] and len(calls) == MAX_FAILED_ATTEMPTS

    # Expired 15-min lock resets the counter (next failure is 401 with failed_count == 1).
    redis_client.hset(key, "locked_until", (utc_now() - timedelta(minutes=1)).isoformat())
    _assert_error(_sign_in(client, unknown, password=wrong_pw, code="123456"), 401, IC)
    assert redis_client.hget(key, "failed_count") == "1" and redis_client.ttl(key) > 15 * 60


def test_ineligible_accounts_match_unknown_email_lockout(
    client: TestClient,
    db_engine: Engine,
    crypto: Crypto,
    redis_client: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def spy_verify(password: str, password_hash: str) -> bool:
        calls.append(password_hash)
        return verify_password(password, password_hash)

    monkeypatch.setattr("mediflow.modules.identity.auth.verify_password", spy_verify)
    invited = _seed(db_engine, crypto, status="invited")
    disabled = _seed(db_engine, crypto, status="disabled")
    patient = _seed(db_engine, crypto, status="active", kind="patient")
    emails = [
        e for e in ("unknown-lock@example.test", invited.email, disabled.email, patient.email)
    ]

    def shape(body: dict[str, Any]) -> dict[str, Any]:
        return {
            k: sorted(v) if k == "fields" and isinstance(v, dict) else v
            for k, v in body.items()
            if k != "request_id"
        }

    reference_401: dict[str, Any] | None = None
    reference_429: dict[str, Any] | None = None
    for idx, email in enumerate(emails):
        # Correct password for seeded accounts proves status/type path ignores password hash.
        bodies_401 = [
            _assert_error(_sign_in(client, email, code="123456"), 401, IC)
            for _ in range(MAX_FAILED_ATTEMPTS)
        ]
        for b in bodies_401:
            assert b["message"] == InvalidCredentials.message
        body_429 = _assert_error(_sign_in(client, email, code="123456"), 429, RL)
        assert body_429["message"] == RateLimited.message

        if idx == 0:
            reference_401, reference_429 = shape(bodies_401[0]), shape(body_429)
        else:
            assert all(shape(b) == reference_401 for b in bodies_401)
            assert shape(body_429) == reference_429

    # 4 identities x 5 non-locked tries = 20 dummy Argon2 verifies (same dummy hash every time).
    assert len(calls) == 4 * MAX_FAILED_ATTEMPTS and len(set(calls)) == 1
    assert len(list(redis_client.scan_iter("mediflow:sign_in:unknown_lockout:*"))) == 4
    with OrmSession(db_engine) as s:
        for account_id in (invited.account_id, disabled.account_id, patient.account_id):
            account = s.get(Account, account_id)
            assert (
                account is not None and account.failed_count == 0 and account.locked_until is None
            )
        assert s.scalar(select(func.count(OutboxEvent.id))) == 0  # no alert emails leaked


def test_totp_replay_rejected_and_window_step_updates(
    client: TestClient, db_engine: Engine, crypto: Crypto
) -> None:
    seeded = _seed(db_engine, crypto)
    base = int(time.time()) // 30 * 30
    first = seeded.totp.at(base)
    _ok(client, seeded, first)
    _assert_error(_sign_in(client, seeded.email, code=first), 401, IC)
    assert _sign_in(client, seeded.email, code=seeded.totp.at(base + 30)).status_code == 200
    with OrmSession(db_engine) as s:
        device, account = s.scalar(select(MfaDevice)), s.get(Account, seeded.account_id)
        assert device is not None and device.last_used_step == (base + 30) // 30
        assert account is not None and account.failed_count == 0  # reset on success


def test_session_idle_hard_expiry_and_disabled_account(
    client: TestClient, db_engine: Engine, crypto: Crypto
) -> None:
    seeded = _seed(db_engine, crypto)
    _ok(client, seeded)
    _sql(db_engine, "UPDATE sessions SET last_seen_at = :v", v=utc_now() - timedelta(minutes=14))
    assert client.get(ME_URL).status_code == 200  # active session touches last_seen_at
    _sql(db_engine, "UPDATE sessions SET last_seen_at = :v", v=utc_now() - timedelta(seconds=930))
    _assert_error(client.get(ME_URL), 401, SE)  # idle > 15 min
    _sql(db_engine, "UPDATE mfa_devices SET last_used_step = NULL")
    _ok(client, seeded)
    _sql(db_engine, "UPDATE sessions SET expires_at = :p", p=utc_now() - timedelta(seconds=1))
    _assert_error(client.get(ME_URL), 401, SE)  # past expires_at
    _sql(db_engine, "UPDATE mfa_devices SET last_used_step = NULL")
    _ok(client, seeded)
    _sql(db_engine, "UPDATE accounts SET status = 'disabled' WHERE id = :i", i=seeded.account_id)
    _assert_error(client.get(ME_URL), 401, SE)  # account not active
    client.cookies.clear()
    _assert_error(client.get(ME_URL), 401, SE)


def test_disable_account_rejects_existing_session_on_next_request(
    client: TestClient, db_engine: Engine, crypto: Crypto, settings: Settings
) -> None:
    # IAM-09: disabling an account ends all its sessions immediately, so a client
    # that still holds its session cookie is rejected on its very next request.
    seeded = _seed(db_engine, crypto)
    _ok(client, seeded)
    assert client.get(ME_URL).status_code == 200
    held_cookie = client.cookies.get(SESSION_COOKIE_NAME)
    assert held_cookie is not None

    now = utc_now()
    with OrmSession(db_engine) as s:
        s.add(
            AccountSession(
                account_id=seeded.account_id,
                token_hash=hash_token("second-active-session"),
                last_seen_at=now,
                expires_at=now + timedelta(hours=12),
            )
        )
        s.commit()

    with OrmSession(db_engine) as s:
        service = IdentityService(s, crypto, settings.app_origin)
        assert service.disable_account(seeded.email.upper()) == 2
        s.commit()

    # Cookie is still held by the client (server does not rely on cookie deletion).
    assert client.cookies.get(SESSION_COOKIE_NAME) == held_cookie
    _assert_error(client.get(ME_URL), 401, SE)  # very next request rejected
    _assert_error(client.get(ME_URL), 401, SE)  # still rejected afterwards

    # Explicit replay of the pre-disable cookie value in a fresh jar also fails.
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE_NAME, held_cookie, domain="testserver")
    _assert_error(client.get(ME_URL), 401, SE)

    with OrmSession(db_engine) as s:
        account = s.scalar(select(Account).where(Account.id == seeded.account_id))
        rows = s.scalars(
            select(AccountSession).where(AccountSession.account_id == seeded.account_id)
        ).all()
        assert account is not None and account.status == "disabled"
        assert len(rows) == 2 and all(row.revoked_at is not None for row in rows)


def test_sign_out_origin_csrf_revocation_and_cookie_clear(
    client: TestClient, db_engine: Engine, crypto: Crypto
) -> None:
    seeded = _seed(db_engine, crypto)
    csrf = _sign_in(client, seeded.email, code=_code(seeded.totp)).json()["csrf_token"]
    raw_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert raw_token
    bad_headers: tuple[dict[str, Any], ...] = (
        {"Origin": "https://evil.example", "X-CSRF-Token": csrf},
        {"Origin": "null", "X-CSRF-Token": csrf},
        {},
        {"X-CSRF-Token": "wrong"},
        {"X-CSRF-Token": "é-non-ascii-token".encode()},  # non-ASCII -> 403, never 500
        {"X-CSRF-Token": b"\xff\xfeinvalid"},
        {"Origin": "https://é.example".encode(), "X-CSRF-Token": csrf.encode("utf-8")},
    )
    for headers in bad_headers:
        _assert_error(client.post(SIGN_OUT_URL, headers=headers), 403, "PERMISSION_DENIED")
    with OrmSession(db_engine) as s:
        row = s.scalar(select(AccountSession))
        assert row is not None and row.revoked_at is None  # failed CSRF/Origin never revokes

    ok = client.post(SIGN_OUT_URL, headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 200 and ok.headers["cache-control"] == "no-store"
    for part in (SESSION_COOKIE_NAME, "Path=/", "HttpOnly", "Secure", "Max-Age=0"):
        assert part in ok.headers["set-cookie"]
    assert SESSION_COOKIE_NAME not in client.cookies
    with OrmSession(db_engine) as s:
        row = s.scalar(select(AccountSession))
        assert row is not None and row.revoked_at is not None
    client.cookies.set(SESSION_COOKIE_NAME, raw_token, path="/")
    _assert_error(client.get(ME_URL), 401, SE)  # revoked session rejected


def test_sign_in_origin_ip_rate_limit_and_auth_no_store(client: TestClient) -> None:
    for bad_origin in ("https://evil.example", "null"):
        resp = _sign_in(client, "a@example.test", code="123456", origin=bad_origin)
        _assert_error(resp, 403, "PERMISSION_DENIED")
    for i in range(30):  # 30 requests / 15 min per IP (fresh email per try isolates IP limit)
        resp = _sign_in(client, f"rate-{i}@example.test", code="123456")
        assert resp.status_code == 401 and resp.json()["code"] == IC
    _assert_error(_sign_in(client, "rate-final@example.test", code="123456"), 429, RL)
    nf = client.get("/api/v1/auth/not-a-route")
    assert nf.status_code == 404 and nf.headers["cache-control"] == "no-store"
