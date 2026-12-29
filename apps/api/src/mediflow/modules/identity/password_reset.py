"""Staff password reset service (IAM-06); services never commit.

Confirm runs password length, HIBP breach check and Argon2id hashing before the
first SQL statement so external network calls stay outside DB transactions.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from mediflow.core.base import utc_now
from mediflow.core.security import Crypto, hash_token, new_random_token
from mediflow.modules.identity.models import Account, AuthToken
from mediflow.modules.identity.models import Session as AccountSession
from mediflow.modules.identity.onboarding import invalid_token_error
from mediflow.modules.identity.outbox import (
    STAFF_PASSWORD_CHANGED_EVENT,
    STAFF_PASSWORD_RESET_EVENT,
    enqueue_event,
)
from mediflow.modules.identity.passwords import BreachChecker, validate_new_password

RESET_TOKEN_TTL_MINUTES = 30


class PasswordResetService:
    def __init__(
        self,
        session: Session,
        crypto: Crypto,
        app_origin: str,
        *,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._session = session
        self._crypto = crypto
        self._app_origin = app_origin.rstrip("/")
        self._now = now

    def request_reset(self, email: str) -> None:
        """Issue a 30-min reset token only for active staff; silently ignore others."""

        normalized = email.strip().lower()
        now = self._now()
        account = self._session.scalar(
            select(Account).where(Account.email == normalized).with_for_update()
        )
        if account is None or account.status != "active" or account.type != "staff":
            return

        # Serialize per account (row lock above) so older links are always dead.
        for token in self._session.scalars(
            select(AuthToken).where(
                AuthToken.account_id == account.id,
                AuthToken.purpose == "reset",
                AuthToken.used_at.is_(None),
            )
        ):
            token.used_at = now

        raw_token = new_random_token()
        self._session.add(
            AuthToken(
                account_id=account.id,
                purpose="reset",
                token_hash=hash_token(raw_token),
                created_at=now,
                expires_at=now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
            )
        )
        link = f"{self._app_origin}/staff/reset-password?token={raw_token}"
        enqueue_event(
            self._session,
            STAFF_PASSWORD_RESET_EVENT,
            {
                "to": account.email,
                "subject": "Reset your MediFlow password",
                "body": (f"Reset your password using this link (valid for 30 minutes): {link}"),
            },
            self._crypto,
        )
        self._session.flush()

    def confirm_reset(self, token: str, password: str, breach_checker: BreachChecker) -> None:
        """Set a new password, consume reset tokens, revoke all sessions, notify user.

        MFA devices and recovery codes are intentionally left unchanged.
        """

        # Policy, breach check and Argon2id run before any SQL statement.
        password_hash = validate_new_password(password, breach_checker)
        now = self._now()

        auth_token = self._session.scalar(
            select(AuthToken).where(AuthToken.token_hash == hash_token(token)).with_for_update()
        )
        if (
            auth_token is None
            or auth_token.purpose != "reset"
            or auth_token.used_at is not None
            or auth_token.expires_at <= now
        ):
            raise invalid_token_error()

        account = self._session.get(Account, auth_token.account_id)
        if account is None or account.type != "staff" or account.status != "active":
            raise invalid_token_error()

        account.password_hash = password_hash
        account.failed_count = 0
        account.locked_until = None
        account.updated_at = now
        auth_token.used_at = now

        # Bulk UPDATEs are current reads in InnoDB (not REPEATABLE READ snapshots),
        # so sessions/tokens committed concurrently after account read are caught too.
        self._session.execute(
            update(AuthToken)
            .where(
                AuthToken.account_id == account.id,
                AuthToken.purpose == "reset",
                AuthToken.used_at.is_(None),
            )
            .values(used_at=now)
            .execution_options(synchronize_session=False)
        )
        self._session.execute(
            update(AccountSession)
            .where(
                AccountSession.account_id == account.id,
                AccountSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, updated_at=now)
            .execution_options(synchronize_session=False)
        )

        enqueue_event(
            self._session,
            STAFF_PASSWORD_CHANGED_EVENT,
            {
                "to": account.email,
                "subject": "Your MediFlow password was changed",
                "body": (
                    "Your MediFlow password was changed. "
                    "If you did not make this change, contact your administrator."
                ),
            },
            self._crypto,
        )
        self._session.flush()
