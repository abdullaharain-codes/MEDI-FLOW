"""Staff session lifecycle, CSRF derivation, and cookie constants (IAM-05, SEC-04).

Services never commit; routers and FastAPI dependencies own transaction commits.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediflow.core.base import utc_now
from mediflow.core.errors import SessionExpired
from mediflow.core.security import hash_token, key_from_hex, new_random_token
from mediflow.modules.identity.models import Account
from mediflow.modules.identity.models import Session as AccountSession

SESSION_COOKIE_NAME = "__Host-mediflow_session"
CSRF_HEADER_NAME = "X-CSRF-Token"
SESSION_TTL_HOURS = 12
SESSION_IDLE_MINUTES = 15
SESSION_TTL = timedelta(hours=SESSION_TTL_HOURS)
SESSION_IDLE_TIMEOUT = timedelta(minutes=SESSION_IDLE_MINUTES)

_CSRF_KEY_DOMAIN = b"mediflow-session-csrf-key-v1"


def csrf_key_from_hex(key_hex: str) -> bytes:
    """Derive a domain-separated HMAC key from the application encryption key."""

    return hmac.new(key_from_hex(key_hex), _CSRF_KEY_DOMAIN, hashlib.sha256).digest()


def compute_csrf_token(raw_token: str, key_hex: str) -> str:
    """HMAC-SHA256 of the raw session token under the domain-separated CSRF key."""

    return hmac.new(
        csrf_key_from_hex(key_hex), raw_token.encode("utf-8"), hashlib.sha256
    ).hexdigest()


@dataclass(frozen=True, slots=True)
class CurrentSession:
    account: Account
    session: AccountSession
    raw_token: str
    csrf_token: str


class SessionService:
    def __init__(
        self,
        session: Session,
        app_encryption_key: str,
        *,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._session = session
        self._app_encryption_key = app_encryption_key
        self._now = now

    def create_session(self, account_id: int, now: datetime) -> tuple[AccountSession, str]:
        """Create a 12-hour session; only the SHA-256 token hash is persisted."""

        raw_token = new_random_token()
        row = AccountSession(
            account_id=account_id,
            token_hash=hash_token(raw_token),
            last_seen_at=now,
            expires_at=now + SESSION_TTL,
            revoked_at=None,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        self._session.flush()
        return row, raw_token

    def validate_session(self, raw_token: str) -> CurrentSession:
        """Validate cookie session and touch last_seen_at (flush only, no commit).

        Rejects revoked, expired (12h), idle-over-15-min, missing and non-active
        accounts with SessionExpired (401 SESSION_EXPIRED).
        """

        now = self._now()
        row = self._session.scalar(
            select(AccountSession).where(AccountSession.token_hash == hash_token(raw_token))
        )
        if row is None:
            raise SessionExpired()
        account = self._session.get(Account, row.account_id)
        if (
            row.revoked_at is not None
            or row.expires_at <= now
            or now - row.last_seen_at > SESSION_IDLE_TIMEOUT
            or account is None
            or account.status != "active"
        ):
            raise SessionExpired()

        row.last_seen_at = now
        row.updated_at = now
        self._session.flush()
        return CurrentSession(
            account=account,
            session=row,
            raw_token=raw_token,
            csrf_token=compute_csrf_token(raw_token, self._app_encryption_key),
        )

    def revoke_session(self, row: AccountSession) -> None:
        """Revoke an active session (flush only, no commit)."""

        now = self._now()
        row.revoked_at = now
        row.updated_at = now
        self._session.flush()
