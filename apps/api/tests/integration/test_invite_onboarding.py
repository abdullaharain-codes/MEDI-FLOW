"""Integration tests for staff invite accept/verify API (IAM-01, IAM-02, SEC-03, SEC-07)."""

from __future__ import annotations

import json
import logging
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, timedelta
from io import StringIO
from threading import Barrier, Event, Thread
from uuid import uuid4

import pyotp
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from httpx import Response
from redis import Redis
from sqlalchemy import Engine, event, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Receive, Scope, Send

from mediflow.core.base import utc_now
from mediflow.core.config import Settings
from mediflow.core.errors import (
    PermissionDenied,
    RateLimited,
    ServiceUnavailable,
    ValidationFailed,
)
from mediflow.core.logging import JsonFormatter, RedactingFilter, configure_logging
from mediflow.core.request_id import REQUEST_ID_HEADER
from mediflow.core.security import (
    Crypto,
    DecryptionError,
    hash_token,
    new_random_token,
    verify_password,
)
from mediflow.main import create_app
from mediflow.modules.identity.models import (
    Account,
    AuthToken,
    MfaDevice,
    OutboxEvent,
    RecoveryCode,
)
from mediflow.modules.identity.models import Session as AccountSession
from mediflow.modules.identity.onboarding import (
    BREACHED_PASSWORD_MESSAGE,
    INVALID_CODE_MESSAGE,
    INVALID_INVITE_TOKEN_MESSAGE,
    PASSWORD_LENGTH_MESSAGE,
    OnboardingService,
)
from mediflow.modules.identity.passwords import BreachChecker, HibpBreachChecker
from mediflow.modules.identity.router import (
    RATE_LIMIT_MAX_REQUESTS,
    RATE_LIMIT_WINDOW_SECONDS,
    get_breach_checker,
    get_db_session,
)
from mediflow.modules.identity.service import IdentityService

pytestmark = pytest.mark.integration

ACCEPT_URL = "/api/v1/auth/invite/accept"
VERIFY_URL = "/api/v1/auth/invite/verify"

_IDENTITY_TABLES = (
    "accounts",
    "mfa_devices",
    "recovery_codes",
    "sessions",
    "auth_tokens",
    "outbox_events",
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


class AllowAllBreachChecker(BreachChecker):
    def is_breached(self, password: str) -> bool:
        return False


class _ClientIpMiddleware:
    """Overrides scope client host with a controllable per-test IP and records it."""

    def __init__(self, app: ASGIApp, current_ip: dict[str, str], seen_ips: set[str]) -> None:
        self.app = app
        self._current_ip = current_ip
        self._seen_ips = seen_ips

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            self._seen_ips.add(self._current_ip["host"])
            mutable_scope = dict(scope)
            mutable_scope["client"] = (self._current_ip["host"], 50000)
            await self.app(mutable_scope, receive, send)
            return
        await self.app(scope, receive, send)


@dataclass
class _TestEnv:
    app: FastAPI
    client: TestClient
    breach: FakeBreachChecker
    current_ip: dict[str, str]
    settings: Settings
    crypto: Crypto
    db_engine: Engine
    redis: Redis


def _rate_limit_key(endpoint: str, ip: str) -> str:
    return f"mediflow:rate_limit:invite_{endpoint}:{ip}"


def _cleanup(db_engine: Engine) -> None:
    with db_engine.begin() as connection:
        for table in reversed(_IDENTITY_TABLES):
            connection.execute(text(f"DELETE FROM {table}"))


def _all_db_strings(db_engine: Engine) -> list[str]:
    strings: list[str] = []
    with db_engine.connect() as connection:
        for table in _IDENTITY_TABLES:
            result = connection.exec_driver_sql(f"SELECT * FROM {table}")
            for row in result:
                strings.extend(value for value in row if isinstance(value, str))
    return strings


@contextmanager
def _capture_json_logs() -> Iterator[StringIO]:
    configure_logging("INFO")
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        yield stream
    finally:
        root.removeHandler(handler)
        handler.close()


@pytest.fixture
def env(
    migrated_test_db: None,
    settings: Settings,
    db_engine: Engine,
    crypto: Crypto,
    redis_client: Redis,
) -> Iterator[_TestEnv]:
    _cleanup(db_engine)
    app = create_app(settings)
    fake_breach = FakeBreachChecker()
    app.dependency_overrides[get_breach_checker] = lambda: fake_breach

    current_ip = {"host": f"203.0.113.{secrets.randbelow(250) + 1}"}
    seen_ips: set[str] = {current_ip["host"]}
    asgi_app = _ClientIpMiddleware(app, current_ip, seen_ips)

    try:
        with TestClient(asgi_app, raise_server_exceptions=False) as test_client:
            yield _TestEnv(
                app=app,
                client=test_client,
                breach=fake_breach,
                current_ip=current_ip,
                settings=settings,
                crypto=crypto,
                db_engine=db_engine,
                redis=redis_client,
            )
    finally:
        app.dependency_overrides.clear()
        keys = [
            _rate_limit_key(endpoint, ip) for ip in seen_ips for endpoint in ("accept", "verify")
        ]
        if keys:
            redis_client.delete(*keys)
        _cleanup(db_engine)


def _headers(settings: Settings) -> dict[str, str]:
    return {"Origin": settings.app_origin}


def _seed_invite(env: _TestEnv) -> tuple[str, int]:
    email = f"staff-{uuid4().hex[:12]}@example.com"
    with Session(env.db_engine) as session:
        service = IdentityService(session, env.crypto, env.settings.app_origin)
        service.invite_staff(email)
        session.commit()

    raw_token: str | None = None
    account_id: int | None = None
    with Session(env.db_engine) as session:
        account = session.scalar(select(Account).where(Account.email == email))
        assert account is not None
        account_id = account.id
        for event_row in session.scalars(select(OutboxEvent)).all():
            assert event_row.encrypted_payload is not None
            payload = json.loads(env.crypto.decrypt(event_row.encrypted_payload))
            if payload.get("to") == email:
                raw_token = payload["body"].rsplit("token=", 1)[1]
    assert raw_token is not None and account_id is not None
    return raw_token, account_id


def _assert_error(
    response: Response,
    status_code: int,
    code: str,
    message: str,
    fields: dict[str, str] | None = None,
) -> None:
    assert response.status_code == status_code
    assert response.headers.get("cache-control") == "no-store"
    body = response.json()
    expected_keys = {"code", "message", "request_id"}
    if fields is not None:
        expected_keys.add("fields")
    assert set(body) == expected_keys
    assert body["code"] == code
    assert body["message"] == message
    assert body["request_id"] == response.headers[REQUEST_ID_HEADER]
    if fields is not None:
        assert body["fields"] == fields


def _assert_invalid_token(response: Response) -> None:
    assert INVALID_INVITE_TOKEN_MESSAGE == "Invite link is invalid or expired."
    _assert_error(
        response,
        422,
        ValidationFailed.code,
        ValidationFailed.message,
        fields={"token": INVALID_INVITE_TOKEN_MESSAGE},
    )


def _assert_invalid_code(response: Response) -> None:
    _assert_error(
        response,
        422,
        ValidationFailed.code,
        ValidationFailed.message,
        fields={"code": INVALID_CODE_MESSAGE},
    )


def _accept_and_get_secret(env: _TestEnv, raw_token: str, password: str) -> str:
    response = env.client.post(
        ACCEPT_URL,
        json={"token": raw_token, "password": password},
        headers=_headers(env.settings),
    )
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"
    body = response.json()
    assert set(body) == {"secret", "otpauth_uri"}
    secret: str = body["secret"]
    return secret


def test_accept_and_verify_invite_happy_path(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    password = "S3cure-Passphrase-For-Staff!"
    other_password = "Different-Passphrase-99-xyz"

    # Pre-existing unconfirmed MFA device must be replaced by /accept.
    with Session(env.db_engine) as session:
        session.add(
            MfaDevice(
                account_id=account_id,
                encrypted_secret=env.crypto.encrypt(
                    pyotp.random_base32(), associated_data=f"mfa:{account_id}"
                ),
                confirmed_at=None,
            )
        )
        session.commit()

    with _capture_json_logs() as log_stream:
        first = env.client.post(
            ACCEPT_URL,
            json={"token": raw_token, "password": other_password},
            headers=_headers(env.settings),
        )
        assert first.status_code == 200
        assert first.headers.get("cache-control") == "no-store"
        first_secret = first.json()["secret"]

        second = env.client.post(
            ACCEPT_URL,
            json={"token": raw_token, "password": password},
            headers=_headers(env.settings),
        )
        assert second.status_code == 200
        assert second.headers.get("cache-control") == "no-store"
        body = second.json()
        assert set(body) == {"secret", "otpauth_uri"}
        secret = body["secret"]
        assert secret != first_secret
        uri = body["otpauth_uri"]
        parsed = urllib.parse.urlsplit(uri)
        assert parsed.scheme == "otpauth" and parsed.netloc == "totp"
        assert "MediFlow" in urllib.parse.unquote(parsed.path)
        query = urllib.parse.parse_qs(parsed.query)
        assert query["issuer"] == ["MediFlow"]
        assert query["secret"] == [secret]

        with Session(env.db_engine) as session:
            account = session.get(Account, account_id)
            assert account is not None
            assert account.status == "invited"
            assert account.password_hash is not None
            assert account.password_hash.startswith("$argon2id$")
            assert verify_password(password, account.password_hash) is True
            assert verify_password(other_password, account.password_hash) is False

            devices = session.scalars(select(MfaDevice)).all()
            assert len(devices) == 1
            device = devices[0]
            assert device.account_id == account_id
            assert device.confirmed_at is None and device.last_used_step is None
            assert device.encrypted_secret != secret
            assert (
                env.crypto.decrypt(device.encrypted_secret, associated_data=f"mfa:{account_id}")
                == secret
            )
            with pytest.raises(DecryptionError):
                env.crypto.decrypt(device.encrypted_secret, associated_data=f"mfa:{account_id + 1}")

            token_row = session.scalar(select(AuthToken))
            assert token_row is not None
            assert token_row.used_at is None  # token stays unused after /accept

        totp = pyotp.TOTP(secret)
        code = totp.now()
        step_before = totp.timecode(int(time.time()))
        verify_response = env.client.post(
            VERIFY_URL,
            json={"token": raw_token, "code": code},
            headers=_headers(env.settings),
        )
        assert verify_response.status_code == 200
        assert verify_response.headers.get("cache-control") == "no-store"
        vbody = verify_response.json()
        assert set(vbody) == {"recovery_codes"}
        recovery_codes: list[str] = vbody["recovery_codes"]
        assert len(recovery_codes) == 10
        assert len(set(recovery_codes)) == 10
        assert all(isinstance(item, str) and item for item in recovery_codes)

        with Session(env.db_engine) as session:
            account = session.get(Account, account_id)
            assert account is not None and account.status == "active"
            assert account.password_hash is not None
            assert verify_password(password, account.password_hash) is True

            confirmed_device = session.scalar(select(MfaDevice))
            assert confirmed_device is not None
            assert confirmed_device.confirmed_at is not None
            assert confirmed_device.confirmed_at.tzinfo is UTC
            assert confirmed_device.last_used_step is not None
            assert totp.generate_otp(confirmed_device.last_used_step) == code
            assert abs(confirmed_device.last_used_step - step_before) <= 1

            token_row = session.scalar(select(AuthToken))
            assert token_row is not None
            assert token_row.used_at is not None and token_row.used_at.tzinfo is UTC

            rc_rows = session.scalars(select(RecoveryCode)).all()
            assert len(rc_rows) == 10
            assert all(row.used_at is None for row in rc_rows)
            assert {row.code_hash for row in rc_rows} == {
                env.crypto.hash_recovery_code(item) for item in recovery_codes
            }
            # No login session was created (no sign-in/session code).
            assert session.scalars(select(AccountSession)).all() == []

        # Once consumed, the token cannot be used again on either endpoint.
        reuse_verify = env.client.post(
            VERIFY_URL,
            json={"token": raw_token, "code": code},
            headers=_headers(env.settings),
        )
        _assert_invalid_token(reuse_verify)
        reuse_accept = env.client.post(
            ACCEPT_URL,
            json={"token": raw_token, "password": password},
            headers=_headers(env.settings),
        )
        _assert_invalid_token(reuse_accept)

    logs = log_stream.getvalue()
    assert "Traceback" not in logs
    for sensitive in (raw_token, password, other_password, secret, first_secret):
        assert sensitive not in logs
    for item in recovery_codes:
        assert item not in logs


@pytest.mark.parametrize(
    "scenario",
    ["expired", "used", "unknown", "reset_purpose", "patient_account", "status_active"],
)
def test_invalid_token_cases_return_uniform_validation_failed(env: _TestEnv, scenario: str) -> None:
    raw_token, account_id = _seed_invite(env)
    password = "Valid-Length-Password-123"

    with Session(env.db_engine) as session:
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None
        account = session.get(Account, account_id)
        assert account is not None
        if scenario == "expired":
            token_row.expires_at = utc_now() - timedelta(seconds=5)
        elif scenario == "used":
            token_row.used_at = utc_now() - timedelta(seconds=5)
        elif scenario == "reset_purpose":
            token_row.purpose = "reset"
        elif scenario == "patient_account":
            account.type = "patient"
        elif scenario == "status_active":
            account.status = "active"
        elif scenario == "unknown":
            pass
        else:
            raise AssertionError(f"Unhandled scenario {scenario}")
        session.commit()

    effective_token = new_random_token() if scenario == "unknown" else raw_token
    accept = env.client.post(
        ACCEPT_URL,
        json={"token": effective_token, "password": password},
        headers=_headers(env.settings),
    )
    _assert_invalid_token(accept)
    assert password not in accept.text and effective_token not in accept.text

    verify = env.client.post(
        VERIFY_URL,
        json={"token": effective_token, "code": "123456"},
        headers=_headers(env.settings),
    )
    _assert_invalid_token(verify)
    assert accept.json()["fields"] == verify.json()["fields"]
    assert effective_token not in verify.text

    with Session(env.db_engine) as session:
        assert session.scalars(select(RecoveryCode)).all() == []
        assert session.scalars(select(MfaDevice)).all() == []
        account_after = session.get(Account, account_id)
        assert account_after is not None and account_after.password_hash is None


def test_verify_without_accepted_enrolment_rejects_code(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    verify_only = env.client.post(
        VERIFY_URL,
        json={"token": raw_token, "code": "123456"},
        headers=_headers(env.settings),
    )
    _assert_invalid_code(verify_only)
    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.status == "invited"
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None and token_row.used_at is None
        assert session.scalars(select(RecoveryCode)).all() == []


def test_expired_token_leaves_password_and_mfa_unchanged(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    with Session(env.db_engine) as session:
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None
        token_row.expires_at = utc_now() - timedelta(minutes=1)
        session.commit()

    password = "AnotherValidPassword123"
    resp = env.client.post(
        ACCEPT_URL,
        json={"token": raw_token, "password": password},
        headers=_headers(env.settings),
    )
    _assert_invalid_token(resp)
    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None
        assert account.password_hash is None
        assert account.status == "invited"


def test_disabled_account_cannot_accept_or_verify_invite(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    secret = _accept_and_get_secret(env, raw_token, "Password-Before-Disable-123")

    # Set status directly while leaving token used_at NULL to isolate account status check.
    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None
        account.status = "disabled"
        session.commit()

    totp_code = pyotp.TOTP(secret).now()
    accept = env.client.post(
        ACCEPT_URL,
        json={"token": raw_token, "password": "AnotherPassword12345"},
        headers=_headers(env.settings),
    )
    _assert_invalid_token(accept)
    verify = env.client.post(
        VERIFY_URL,
        json={"token": raw_token, "code": totp_code},
        headers=_headers(env.settings),
    )
    _assert_invalid_token(verify)

    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.status == "disabled"
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None and token_row.used_at is None
        assert session.scalars(select(RecoveryCode)).all() == []
        devices = session.scalars(select(MfaDevice)).all()
        assert len(devices) == 1
        assert devices[0].confirmed_at is None


@pytest.mark.parametrize("bad_password", ["tooShort123", "a" * 11, "a" * 129, ""])
def test_short_and_overlong_passwords_refused_without_echo(
    env: _TestEnv, bad_password: str
) -> None:
    raw_token, account_id = _seed_invite(env)
    assert len(bad_password) in (0, 11, 129)

    response = env.client.post(
        ACCEPT_URL,
        json={"token": raw_token, "password": bad_password},
        headers=_headers(env.settings),
    )
    _assert_error(
        response,
        422,
        ValidationFailed.code,
        ValidationFailed.message,
        fields={"password": PASSWORD_LENGTH_MESSAGE},
    )
    if bad_password:
        assert bad_password not in response.text
    assert raw_token not in response.text
    assert env.breach.calls == 0  # local length rule short-circuits before breach API

    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.password_hash is None
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None and token_row.used_at is None


def test_password_has_no_composition_rules_and_allows_12_and_128(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    twelve_lowercase = "abcdefghijkl"  # 12 lowercase letters: no digit/upper/symbol rules.
    assert len(twelve_lowercase) == 12
    _accept_and_get_secret(env, raw_token, twelve_lowercase)

    max_length_password = "A" * 128
    assert len(max_length_password) == 128
    _accept_and_get_secret(env, raw_token, max_length_password)

    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.password_hash is not None
        assert verify_password(max_length_password, account.password_hash) is True


def test_breached_password_is_refused(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    password = "Known-Breached-Password-42!"
    env.breach.breached = True

    response = env.client.post(
        ACCEPT_URL,
        json={"token": raw_token, "password": password},
        headers=_headers(env.settings),
    )
    _assert_error(
        response,
        422,
        ValidationFailed.code,
        ValidationFailed.message,
        fields={"password": BREACHED_PASSWORD_MESSAGE},
    )
    assert password not in response.text and raw_token not in response.text
    assert env.breach.calls == 1

    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.password_hash is None
        assert session.scalars(select(MfaDevice)).all() == []
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None and token_row.used_at is None

    env.breach.breached = False
    assert _accept_and_get_secret(env, raw_token, password)


def test_breach_service_unavailable_refuses_with_503_service_unavailable(
    env: _TestEnv,
) -> None:
    raw_token, account_id = _seed_invite(env)
    password = "StrongPassword-When-Breach-Down-1"
    env.breach.unavailable = True

    response = env.client.post(
        ACCEPT_URL,
        json={"token": raw_token, "password": password},
        headers=_headers(env.settings),
    )
    assert ServiceUnavailable.code == "SERVICE_UNAVAILABLE"
    assert ServiceUnavailable.status_code == 503
    _assert_error(response, 503, "SERVICE_UNAVAILABLE", ServiceUnavailable.message)
    assert password not in response.text and raw_token not in response.text

    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.password_hash is None
        assert session.scalars(select(MfaDevice)).all() == []
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None and token_row.used_at is None


def _record_request_sessions(request: Request) -> Iterator[Session]:
    engine: Engine = request.app.state.db_engine
    with Session(engine) as session:
        request.app.state.recorded_sessions.append(session)
        yield session


def test_real_hibp_network_failure_returns_503_and_runs_outside_db_transaction(
    env: _TestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_token, account_id = _seed_invite(env)
    password = "NetworkFailure-Test-Passphrase-77"
    env.app.dependency_overrides[get_breach_checker] = HibpBreachChecker
    env.app.state.recorded_sessions = []
    env.app.dependency_overrides[get_db_session] = _record_request_sessions

    executed_sql: list[str] = []

    def _on_cursor(_conn: object, _cursor: object, statement: str, *_args: object) -> None:
        executed_sql.append(statement)

    def raise_url_error(request: object, timeout: object = None) -> object:
        # External HTTP call runs with zero SQL executed and no open DB transaction.
        assert executed_sql == []
        recorded: list[Session] = env.app.state.recorded_sessions
        assert len(recorded) == 1
        assert all(not session.in_transaction() for session in recorded)
        assert timeout == 5
        assert isinstance(request, urllib.request.Request)
        assert password not in request.full_url
        raise urllib.error.URLError("simulated HIBP outage")

    app_engine: Engine = env.app.state.db_engine
    event.listen(app_engine, "before_cursor_execute", _on_cursor)
    monkeypatch.setattr(urllib.request, "urlopen", raise_url_error)
    try:
        with _capture_json_logs() as log_stream:
            response = env.client.post(
                ACCEPT_URL,
                json={"token": raw_token, "password": password},
                headers=_headers(env.settings),
            )
        # No SQL at all ran on the endpoint session because breach check failed first.
        assert executed_sql == []
    finally:
        event.remove(app_engine, "before_cursor_execute", _on_cursor)

    _assert_error(response, 503, "SERVICE_UNAVAILABLE", ServiceUnavailable.message)
    assert password not in response.text and raw_token not in response.text
    assert password not in log_stream.getvalue() and raw_token not in log_stream.getvalue()

    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.password_hash is None


def test_breach_check_runs_before_db_transaction_starts(env: _TestEnv) -> None:
    raw_token, _ = _seed_invite(env)
    env.app.state.recorded_sessions = []
    env.app.dependency_overrides[get_db_session] = _record_request_sessions

    seen_sql_count_at_breach: list[int] = []
    seen_in_tx_at_breach: list[bool] = []
    executed_sql: list[str] = []

    def _on_cursor(_conn: object, _cursor: object, statement: str, *_args: object) -> None:
        executed_sql.append(statement)

    def _check_breach_timing() -> None:
        seen_sql_count_at_breach.append(len(executed_sql))
        recorded: list[Session] = env.app.state.recorded_sessions
        assert len(recorded) == 1
        seen_in_tx_at_breach.append(any(s.in_transaction() for s in recorded))

    app_engine: Engine = env.app.state.db_engine
    event.listen(app_engine, "before_cursor_execute", _on_cursor)
    env.breach.on_check = _check_breach_timing
    try:
        response = env.client.post(
            ACCEPT_URL,
            json={"token": raw_token, "password": "TimingCheckPassword-12345"},
            headers=_headers(env.settings),
        )
        assert response.status_code == 200
        assert seen_sql_count_at_breach == [0]
        assert seen_in_tx_at_breach == [False]
        assert len(executed_sql) >= 1  # DB SQL only runs after breach check passes
    finally:
        env.breach.on_check = None
        event.remove(app_engine, "before_cursor_execute", _on_cursor)


def test_wrong_totp_code_rejected_and_state_unchanged(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    password = "CorrectPassword-For-WrongTOTP-1"
    secret = _accept_and_get_secret(env, raw_token, password)
    totp = pyotp.TOTP(secret)

    now_ts = int(time.time())
    timecode = totp.timecode(now_ts)
    window_codes = {totp.generate_otp(timecode + i) for i in (-1, 0, 1)}

    wrong_six = next(
        f"{candidate:06d}"
        for candidate in range(100000, 100100)
        if f"{candidate:06d}" not in window_codes
    )
    outside_window_code = next(
        candidate
        for candidate in (totp.generate_otp(timecode + offset) for offset in (2, -2, 3, -3, 4, -4))
        if candidate not in window_codes
    )

    for bad_code in (wrong_six, outside_window_code, "12345", "abcdef"):
        response = env.client.post(
            VERIFY_URL,
            json={"token": raw_token, "code": bad_code},
            headers=_headers(env.settings),
        )
        _assert_invalid_code(response)
        assert bad_code not in response.text

    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.status == "invited"
        device = session.scalar(select(MfaDevice))
        assert device is not None
        assert device.confirmed_at is None and device.last_used_step is None
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None and token_row.used_at is None
        assert session.scalars(select(RecoveryCode)).all() == []


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_verify_accepts_window_1_and_stores_exact_matched_step(env: _TestEnv, offset: int) -> None:
    raw_token, account_id = _seed_invite(env)
    fixed_now = utc_now().replace(microsecond=123456)
    password = "ExactStepPassword-123"

    with Session(env.db_engine) as session:
        service = OnboardingService(session, env.crypto, now=lambda: fixed_now)
        enrollment = service.accept_invite(raw_token, password, AllowAllBreachChecker())
        # Service must never commit: a separate connection cannot see uncommitted changes.
        with Session(env.db_engine) as observer:
            assert observer.scalar(select(MfaDevice)) is None
        session.commit()
        secret = enrollment.secret

    totp = pyotp.TOTP(secret)
    timestamp = int(fixed_now.timestamp())
    expected_step = timestamp // 30 + offset
    assert len({totp.generate_otp(expected_step + delta) for delta in (-1, 0, 1)}) == 3
    code = totp.at(timestamp, counter_offset=offset)

    with Session(env.db_engine) as session:
        service = OnboardingService(session, env.crypto, now=lambda: fixed_now)
        codes = service.verify_invite(raw_token, code)
        assert len(codes) == 10
        # Still uncommitted before router/caller commits.
        with Session(env.db_engine) as observer:
            account_observed = observer.get(Account, account_id)
            assert account_observed is not None and account_observed.status == "invited"
            assert observer.scalars(select(RecoveryCode)).all() == []
        session.commit()

    with Session(env.db_engine) as session:
        device = session.scalar(select(MfaDevice))
        assert device is not None
        assert device.last_used_step == expected_step
        assert device.confirmed_at == fixed_now
        assert device.confirmed_at.tzinfo is UTC
        account = session.get(Account, account_id)
        assert account is not None and account.status == "active"
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None and token_row.used_at == fixed_now


def test_bad_or_missing_origin_returns_403_permission_denied(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    password = "OriginGuardPassword-123"
    bad_origins = [None, "https://evil.example.com", env.settings.app_origin + "/", "null"]

    calls_before = env.breach.calls
    for origin in bad_origins:
        headers = {} if origin is None else {"Origin": origin}
        response = env.client.post(
            ACCEPT_URL,
            json={"token": raw_token, "password": password},
            headers=headers,
        )
        _assert_error(response, 403, PermissionDenied.code, PermissionDenied.message)
        assert PermissionDenied.code == "PERMISSION_DENIED"
        assert raw_token not in response.text and password not in response.text

    assert env.breach.calls == calls_before  # rejected before breach service
    with Session(env.db_engine) as session:
        account = session.get(Account, account_id)
        assert account is not None and account.password_hash is None

    secret = _accept_and_get_secret(env, raw_token, password)
    for origin in bad_origins:
        headers = {} if origin is None else {"Origin": origin}
        response = env.client.post(
            VERIFY_URL,
            json={"token": raw_token, "code": pyotp.TOTP(secret).now()},
            headers=headers,
        )
        _assert_error(response, 403, "PERMISSION_DENIED", PermissionDenied.message)


def test_rate_limit_10_per_15_min_per_ip_each_endpoint(env: _TestEnv) -> None:
    octet1 = secrets.randbelow(250) + 1
    octet2 = (octet1 % 250) + 1
    ip1 = f"198.51.100.{octet1}"
    ip2 = f"198.51.100.{octet2}"
    for ip in (ip1, ip2):
        env.redis.delete(_rate_limit_key("accept", ip), _rate_limit_key("verify", ip))

    env.current_ip["host"] = ip1
    invalid_token = new_random_token()
    body = {"token": invalid_token, "password": "RateLimitPassword123"}
    assert RATE_LIMIT_MAX_REQUESTS == 10

    # Requests 1..10 on /accept are processed normally (422 invalid token).
    for _ in range(10):
        response = env.client.post(ACCEPT_URL, json=body, headers=_headers(env.settings))
        _assert_invalid_token(response)

    # 11th on /accept -> 429 RATE_LIMITED.
    eleventh = env.client.post(ACCEPT_URL, json=body, headers=_headers(env.settings))
    _assert_error(eleventh, 429, "RATE_LIMITED", RateLimited.message)
    assert RateLimited.code == "RATE_LIMITED"
    assert invalid_token not in eleventh.text and body["password"] not in eleventh.text

    # TTL set to 15 minutes (900s).
    accept_key = _rate_limit_key("accept", ip1)
    ttl = env.redis.ttl(accept_key)
    assert RATE_LIMIT_WINDOW_SECONDS == 900
    assert 850 < ttl <= 900

    # Different IP is not affected on /accept.
    env.current_ip["host"] = ip2
    other_ip = env.client.post(ACCEPT_URL, json=body, headers=_headers(env.settings))
    assert other_ip.status_code == 422 and other_ip.json()["code"] == "VALIDATION_FAILED"

    # Same exhausted IP still has its own separate 10-request bucket on /verify ("each").
    env.current_ip["host"] = ip1
    verify_body = {"token": invalid_token, "code": "123456"}
    for _ in range(10):
        response = env.client.post(VERIFY_URL, json=verify_body, headers=_headers(env.settings))
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_FAILED"
        assert response.headers.get("cache-control") == "no-store"

    eleventh_verify = env.client.post(VERIFY_URL, json=verify_body, headers=_headers(env.settings))
    _assert_error(eleventh_verify, 429, RateLimited.code, RateLimited.message)
    verify_ttl = env.redis.ttl(_rate_limit_key("verify", ip1))
    assert 850 < verify_ttl <= 900

    # Origin guard runs before rate limit (still 403, not 429, even for limited IP).
    bad_origin = env.client.post(
        ACCEPT_URL,
        json=body,
        headers={"Origin": "https://evil.example.com"},
    )
    _assert_error(bad_origin, 403, PermissionDenied.code, PermissionDenied.message)


def test_schema_validation_errors_are_422_and_never_echo_input(env: _TestEnv) -> None:
    raw_token, _ = _seed_invite(env)
    password = "SchemaValidationSecretPassword99!"
    response = env.client.post(
        ACCEPT_URL,
        json={"token": raw_token, "password": password, "extra_field": password},
        headers=_headers(env.settings),
    )
    _assert_error(
        response,
        422,
        ValidationFailed.code,
        ValidationFailed.message,
        fields={"extra_field": "Invalid value."},
    )
    assert password not in response.text
    assert raw_token not in response.text
    assert env.breach.calls == 0


def test_no_raw_secret_token_password_code_or_recovery_codes_stored_or_logged(
    env: _TestEnv,
) -> None:
    raw_token, account_id = _seed_invite(env)
    password = "UltraSecretPassphrase-Zx9Qw8Er7Ty6!"
    secret = ""
    totp_code = ""
    recovery_codes: list[str] = []

    with _capture_json_logs() as log_stream:
        secret = _accept_and_get_secret(env, raw_token, password)
        totp_code = pyotp.TOTP(secret).now()
        verify_response = env.client.post(
            VERIFY_URL,
            json={"token": raw_token, "code": totp_code},
            headers=_headers(env.settings),
        )
        assert verify_response.status_code == 200
        recovery_codes = verify_response.json()["recovery_codes"]

    with Session(env.db_engine) as session:
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None
        assert token_row.token_hash == hash_token(raw_token)
        assert token_row.token_hash != raw_token

        rc_rows = session.scalars(select(RecoveryCode)).all()
        code_hashes = {row.code_hash for row in rc_rows}
        assert len(code_hashes) == 10
        assert all(len(value) == 64 for value in code_hashes)
        for item in recovery_codes:
            assert item not in code_hashes
            assert hash_token(item) not in code_hashes  # HMAC-keyed, not plain SHA-256
            assert env.crypto.hash_recovery_code(item) in code_hashes
        assert totp_code not in code_hashes

    # Never a column string equal to the 6-digit code (exact equality, no hex-substring flake).
    values = _all_db_strings(env.db_engine)
    assert all(value != totp_code for value in values)
    for sensitive in (raw_token, password, secret, *recovery_codes):
        assert all(sensitive not in value for value in values)

    logs = log_stream.getvalue()
    assert "Traceback" not in logs
    for sensitive in (raw_token, password, secret, totp_code, *recovery_codes):
        assert sensitive not in logs


def test_concurrent_verify_redeems_invite_exactly_once(env: _TestEnv) -> None:
    raw_token, account_id = _seed_invite(env)
    secret = _accept_and_get_secret(env, raw_token, "ConcurrentVerifyPass123")
    code = pyotp.TOTP(secret).now()
    barrier = Barrier(2)

    def worker() -> tuple[str, dict[str, str] | None]:
        barrier.wait(timeout=10)
        with Session(env.db_engine) as session:
            service = OnboardingService(session, env.crypto)
            try:
                codes = service.verify_invite(raw_token, code)
                session.commit()
                return ("ok", {"count": str(len(codes))})
            except ValidationFailed as exc:
                session.rollback()
                return ("invalid", exc.fields)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker) for _ in range(2)]
        results = [future.result(timeout=20) for future in futures]

    outcomes = sorted(result[0] for result in results)
    assert outcomes == ["invalid", "ok"]
    invalid_results = [result[1] for result in results if result[0] == "invalid"]
    assert invalid_results == [{"token": INVALID_INVITE_TOKEN_MESSAGE}]

    with Session(env.db_engine) as session:
        assert len(session.scalars(select(RecoveryCode)).all()) == 10
        account = session.get(Account, account_id)
        assert account is not None and account.status == "active"
        token_row = session.scalar(select(AuthToken))
        assert token_row is not None and token_row.used_at is not None


def test_token_row_locked_with_for_update_blocks_concurrent_redemption(env: _TestEnv) -> None:
    # SQL emitted for the lock compiles to SELECT ... FOR UPDATE on MySQL.
    stmt = select(AuthToken).where(AuthToken.token_hash == hash_token("x")).with_for_update()
    assert "FOR UPDATE" in str(stmt.compile(dialect=mysql.dialect()))

    raw_token, _ = _seed_invite(env)
    secret = _accept_and_get_secret(env, raw_token, "RowLockTestPassword123")
    code = pyotp.TOTP(secret).now()

    with Session(env.db_engine) as holder:
        locked_row = holder.scalar(
            select(AuthToken).where(AuthToken.token_hash == hash_token(raw_token)).with_for_update()
        )
        assert locked_row is not None

        started = Event()
        finished = Event()
        outcomes: list[int] = []

        def contender() -> None:
            try:
                started.set()
                with Session(env.db_engine) as session:
                    service = OnboardingService(session, env.crypto)
                    codes = service.verify_invite(raw_token, code)
                    session.commit()
                    outcomes.append(len(codes))
            finally:
                finished.set()

        thread = Thread(target=contender, daemon=True)
        thread.start()
        try:
            assert started.wait(timeout=5)
            # If verify_invite did not lock the token row FOR UPDATE it would finish immediately.
            assert not finished.wait(timeout=1.0)
            holder.commit()  # release the row lock
        except BaseException:
            holder.rollback()
            thread.join(timeout=15)
            raise

    thread.join(timeout=15)
    assert finished.is_set() and outcomes == [10]
