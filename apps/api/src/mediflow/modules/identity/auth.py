"""Staff sign-in service (IAM-02, IAM-04); services never commit.

The caller (router) commits on success AND on InvalidCredentials so failed_count
increments, lock timestamps and outbox lockout alerts are persisted despite 401.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final, NoReturn

import pyotp
from pyotp.exceptions import OTPVerificationError
from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from mediflow.core.base import utc_now
from mediflow.core.errors import InvalidCredentials, RateLimited
from mediflow.core.security import Crypto, hash_password, verify_password
from mediflow.modules.identity.models import Account, MfaDevice, RecoveryCode
from mediflow.modules.identity.outbox import STAFF_LOCKOUT_ALERT_EVENT, enqueue_event
from mediflow.modules.identity.sessions import SessionService, compute_csrf_token

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
LOCKOUT_DURATION = timedelta(minutes=LOCKOUT_MINUTES)
LOCKOUT_TTL_SECONDS = int(LOCKOUT_DURATION.total_seconds())

_TOTP_CODE_RE = re.compile(r"[0-9]{6}")
_UNKNOWN_KEY_PREFIX = "mediflow:sign_in:unknown_lockout"
# Fixed non-credential hash so unknown accounts run one real Argon2id verify.
_DUMMY_PASSWORD_HASH: Final = hash_password("timing-parity-dummy-not-a-user-password")


@dataclass(frozen=True, slots=True)
class SignInResult:
    email: str
    raw_token: str
    csrf_token: str


@dataclass(frozen=True, slots=True)
class _SecondFactorResult:
    ok: bool
    device: MfaDevice | None = None
    step: int | None = None
    recovery: RecoveryCode | None = None


def _iso_z(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _locked_error(locked_until: datetime) -> RateLimited:
    return RateLimited(fields={"retry_at": _iso_z(locked_until)})


class AuthService:
    def __init__(
        self,
        session: Session,
        crypto: Crypto,
        redis_client: Redis,
        app_encryption_key: str,
        *,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._session = session
        self._crypto = crypto
        self._redis = redis_client
        self._app_encryption_key = app_encryption_key
        self._now = now

    def _unknown_key(self, normalized_email: str) -> str:
        digest = hashlib.sha256(normalized_email.encode("utf-8")).hexdigest()
        return f"{_UNKNOWN_KEY_PREFIX}:{digest}"

    def _read_unknown(self, key: str, now: datetime) -> tuple[int, datetime | None]:
        data = {str(k): str(v) for k, v in self._redis.hgetall(key).items()}
        failed_count = int(data.get("failed_count", "0") or "0")
        locked_raw = data.get("locked_until", "")
        locked_until = datetime.fromisoformat(locked_raw) if locked_raw else None
        if locked_until is not None and locked_until <= now:
            # Expired lock starts a fresh failure window, matching DB accounts.
            return 0, None
        return failed_count, locked_until

    def _handle_unknown_account(
        self, normalized_email: str, password: str, now: datetime
    ) -> NoReturn:
        """Mirror account lockout for unknown emails without revealing existence."""

        key = self._unknown_key(normalized_email)
        count, locked_until = self._read_unknown(key, now)
        if locked_until is not None and locked_until > now:
            raise _locked_error(locked_until)

        # Unknown emails always run exactly one Argon2id verification.
        verify_password(password, _DUMMY_PASSWORD_HASH)

        count += 1
        next_lock = now + LOCKOUT_DURATION if count >= MAX_FAILED_ATTEMPTS else None
        pipe = self._redis.pipeline(transaction=True)
        pipe.hset(
            key,
            mapping={
                "failed_count": str(count),
                "locked_until": _iso_z(next_lock) if next_lock is not None else "",
            },
        )
        pipe.expire(key, LOCKOUT_TTL_SECONDS)
        pipe.execute()
        raise InvalidCredentials()

    def _record_known_failure(self, account: Account, now: datetime) -> None:
        account.failed_count += 1
        if account.failed_count >= MAX_FAILED_ATTEMPTS:
            account.locked_until = now + LOCKOUT_DURATION
            enqueue_event(
                self._session,
                STAFF_LOCKOUT_ALERT_EVENT,
                {
                    "to": account.email,
                    "subject": "MediFlow sign-in lockout alert",
                    "body": (
                        "Your MediFlow staff account has been locked for 15 minutes "
                        "after 5 failed sign-in attempts. If this was not you, sign in "
                        "after the lock expires and change your password if needed."
                    ),
                },
                self._crypto,
            )
        account.updated_at = now
        self._session.flush()

    def _verify_second_factor(
        self,
        account: Account,
        code: str | None,
        recovery_code: str | None,
        now: datetime,
    ) -> _SecondFactorResult:
        if recovery_code is not None:
            code_hash = self._crypto.hash_recovery_code(recovery_code)
            row = self._session.scalar(
                select(RecoveryCode)
                .where(
                    RecoveryCode.account_id == account.id,
                    RecoveryCode.code_hash == code_hash,
                    RecoveryCode.used_at.is_(None),
                )
                .limit(1)
            )
            if row is None:
                return _SecondFactorResult(ok=False)
            return _SecondFactorResult(ok=True, recovery=row)

        device = self._session.scalar(
            select(MfaDevice)
            .where(MfaDevice.account_id == account.id, MfaDevice.confirmed_at.is_not(None))
            .order_by(MfaDevice.id.desc())
            .limit(1)
        )
        if device is None or code is None or not _TOTP_CODE_RE.fullmatch(code):
            return _SecondFactorResult(ok=False)

        secret = self._crypto.decrypt(device.encrypted_secret, associated_data=f"mfa:{account.id}")
        try:
            step = pyotp.TOTP(secret).verify_and_get_timecode(
                code, for_time=int(now.timestamp()), valid_window=1
            )
        except OTPVerificationError:
            return _SecondFactorResult(ok=False)
        if device.last_used_step is not None and step <= device.last_used_step:
            return _SecondFactorResult(ok=False)
        return _SecondFactorResult(ok=True, device=device, step=step)

    def sign_in(
        self,
        email: str,
        password: str,
        code: str | None,
        recovery_code: str | None,
    ) -> SignInResult:
        """Authenticate staff password + TOTP or recovery code; never commits."""

        now = self._now()
        normalized_email = email.strip().lower()
        account = self._session.scalar(
            select(Account).where(Account.email == normalized_email).with_for_update()
        )
        if account is None:
            self._handle_unknown_account(normalized_email, password, now)

        if account.locked_until is not None and account.locked_until > now:
            raise _locked_error(account.locked_until)
        if account.locked_until is not None:
            account.failed_count = 0
            account.locked_until = None

        if account.password_hash is not None:
            password_ok = verify_password(password, account.password_hash)
        else:
            verify_password(password, _DUMMY_PASSWORD_HASH)
            password_ok = False

        if account.status != "active" or account.type != "staff" or not password_ok:
            if account.status == "active" and account.type == "staff":
                self._record_known_failure(account, now)
            self._session.flush()
            raise InvalidCredentials()

        second_factor = self._verify_second_factor(account, code, recovery_code, now)
        if not second_factor.ok:
            self._record_known_failure(account, now)
            self._session.flush()
            raise InvalidCredentials()

        if second_factor.device is not None and second_factor.step is not None:
            second_factor.device.last_used_step = second_factor.step
            second_factor.device.updated_at = now
        if second_factor.recovery is not None:
            second_factor.recovery.used_at = now

        account.failed_count = 0
        account.locked_until = None
        account.updated_at = now

        sessions = SessionService(self._session, self._app_encryption_key, now=self._now)
        _, raw_token = sessions.create_session(account.id, now)
        self._session.flush()
        return SignInResult(
            email=account.email,
            raw_token=raw_token,
            csrf_token=compute_csrf_token(raw_token, self._app_encryption_key),
        )
