"""Staff invite onboarding service (IAM-01, IAM-02); never commits.

Password length, breach check and Argon2id hashing run before the first SQL
statement so no external network call happens inside a database transaction.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import pyotp
from pyotp.exceptions import OTPVerificationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from mediflow.core.base import utc_now
from mediflow.core.errors import ValidationFailed
from mediflow.core.security import Crypto, hash_token, new_recovery_code
from mediflow.modules.identity.models import Account, AuthToken, MfaDevice, RecoveryCode
from mediflow.modules.identity.passwords import (
    BREACHED_PASSWORD_MESSAGE as BREACHED_PASSWORD_MESSAGE,
)
from mediflow.modules.identity.passwords import (
    MAX_PASSWORD_LENGTH as MAX_PASSWORD_LENGTH,
)
from mediflow.modules.identity.passwords import (
    MIN_PASSWORD_LENGTH as MIN_PASSWORD_LENGTH,
)
from mediflow.modules.identity.passwords import (
    PASSWORD_LENGTH_MESSAGE as PASSWORD_LENGTH_MESSAGE,
)
from mediflow.modules.identity.passwords import (
    BreachChecker,
    validate_new_password,
)
from mediflow.modules.identity.passwords import validate_password_length as validate_password_length

RECOVERY_CODE_COUNT = 10
MFA_ISSUER = "MediFlow"

INVALID_INVITE_TOKEN_MESSAGE = "Invite link is invalid or expired."
INVALID_CODE_MESSAGE = "The verification code is invalid or expired."

_TOTP_CODE_RE = re.compile(r"[0-9]{6}")


@dataclass(frozen=True, slots=True)
class MfaEnrollment:
    secret: str
    otpauth_uri: str


def invalid_token_error() -> ValidationFailed:
    return ValidationFailed(fields={"token": INVALID_INVITE_TOKEN_MESSAGE})


class OnboardingService:
    def __init__(
        self,
        session: Session,
        crypto: Crypto,
        *,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._session = session
        self._crypto = crypto
        self._now = now

    def _lock_valid_invite(self, token: str, now: datetime) -> tuple[AuthToken, Account]:
        """Lock the invite token row FOR UPDATE and validate token and staff account."""

        token_hash = hash_token(token)
        auth_token = self._session.scalar(
            select(AuthToken).where(AuthToken.token_hash == token_hash).with_for_update()
        )
        if (
            auth_token is None
            or auth_token.purpose != "invite"
            or auth_token.used_at is not None
            or auth_token.expires_at <= now
        ):
            raise invalid_token_error()

        account = self._session.get(Account, auth_token.account_id)
        if account is None or account.type != "staff" or account.status != "invited":
            raise invalid_token_error()
        return auth_token, account

    def accept_invite(
        self, token: str, password: str, breach_checker: BreachChecker
    ) -> MfaEnrollment:
        """Set password hash and an unconfirmed MFA device; leave token unused.

        The caller (router) owns the transaction commit and rollback.
        """

        # 1. Local length rule, external breach check and hash before any SQL starts.
        password_hash = validate_new_password(password, breach_checker)

        # 2. Single DB transaction (committed by the router): lock token row and apply.
        now = self._now()
        _, account = self._lock_valid_invite(token, now)

        unconfirmed_devices = self._session.scalars(
            select(MfaDevice).where(
                MfaDevice.account_id == account.id,
                MfaDevice.confirmed_at.is_(None),
            )
        ).all()
        for device in unconfirmed_devices:
            self._session.delete(device)

        secret = pyotp.random_base32()
        aad = f"mfa:{account.id}"
        self._session.add(
            MfaDevice(
                account_id=account.id,
                encrypted_secret=self._crypto.encrypt(secret, associated_data=aad),
                confirmed_at=None,
                last_used_step=None,
                created_at=now,
                updated_at=now,
            )
        )
        account.password_hash = password_hash
        account.updated_at = now
        self._session.flush()

        otpauth_uri = pyotp.TOTP(secret).provisioning_uri(
            name=account.email, issuer_name=MFA_ISSUER
        )
        return MfaEnrollment(secret=secret, otpauth_uri=otpauth_uri)

    def verify_invite(self, token: str, code: str) -> list[str]:
        """Confirm TOTP enrolment and issue 10 recovery codes; never creates a login session."""

        now = self._now()
        auth_token, account = self._lock_valid_invite(token, now)

        device = self._session.scalar(
            select(MfaDevice)
            .where(
                MfaDevice.account_id == account.id,
                MfaDevice.confirmed_at.is_(None),
            )
            .order_by(MfaDevice.id.desc())
            .limit(1)
            .with_for_update()
        )
        if device is None or not _TOTP_CODE_RE.fullmatch(code):
            raise ValidationFailed(fields={"code": INVALID_CODE_MESSAGE})

        secret = self._crypto.decrypt(device.encrypted_secret, associated_data=f"mfa:{account.id}")
        totp = pyotp.TOTP(secret)
        try:
            step = totp.verify_and_get_timecode(code, for_time=int(now.timestamp()), valid_window=1)
        except OTPVerificationError:
            raise ValidationFailed(fields={"code": INVALID_CODE_MESSAGE}) from None

        if device.last_used_step is not None and step <= device.last_used_step:
            raise ValidationFailed(fields={"code": INVALID_CODE_MESSAGE})

        device.confirmed_at = now
        device.last_used_step = step
        device.updated_at = now

        recovery_codes: list[str] = []
        seen_hashes: set[str] = set()
        while len(recovery_codes) < RECOVERY_CODE_COUNT:
            candidate = new_recovery_code()
            code_hash = self._crypto.hash_recovery_code(candidate)
            if code_hash in seen_hashes:
                continue
            seen_hashes.add(code_hash)
            recovery_codes.append(candidate)
            self._session.add(
                RecoveryCode(
                    account_id=account.id,
                    code_hash=code_hash,
                    used_at=None,
                    created_at=now,
                )
            )

        account.status = "active"
        account.updated_at = now
        auth_token.used_at = now
        self._session.flush()
        return recovery_codes
