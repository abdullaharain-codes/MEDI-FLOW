"""Identity application rules; services never commit."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediflow.core.base import utc_now
from mediflow.core.security import Crypto, hash_token, new_random_token
from mediflow.core.ulid import new_ulid
from mediflow.modules.identity.models import Account, AuthToken
from mediflow.modules.identity.models import Session as AccountSession
from mediflow.modules.identity.outbox import STAFF_INVITE_EVENT, enqueue_event

INVITE_TTL_HOURS = 48
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


@dataclass(frozen=True, slots=True)
class InviteResult:
    public_id: str
    expires_at: datetime


class IdentityService:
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

    def invite_staff(self, email: str) -> InviteResult:
        """Create an invited staff account and queue a 48h single-use invite email."""

        normalized = email.strip().lower()
        if not _EMAIL_RE.fullmatch(normalized) or len(normalized) > 255:
            raise ValueError("A valid email address is required")

        now = self._now()
        account = Account(
            type="staff",
            public_id=new_ulid(),
            email=normalized,
            status="invited",
            created_at=now,
            updated_at=now,
        )
        self._session.add(account)
        self._session.flush()

        raw_token = new_random_token()
        expires_at = now + timedelta(hours=INVITE_TTL_HOURS)
        self._session.add(
            AuthToken(
                account_id=account.id,
                purpose="invite",
                token_hash=hash_token(raw_token),
                created_at=now,
                expires_at=expires_at,
            )
        )
        link = f"{self._app_origin}/staff/accept-invite?token={raw_token}"
        enqueue_event(
            self._session,
            STAFF_INVITE_EVENT,
            {
                "to": normalized,
                "subject": "Your MediFlow staff invite",
                "body": f"Accept your invite using this link: {link}",
            },
            self._crypto,
        )
        return InviteResult(public_id=account.public_id, expires_at=expires_at)

    def disable_account(self, email: str) -> int:
        """Disable an account and revoke all of its active sessions."""

        normalized = email.strip().lower()
        account = self._session.scalar(select(Account).where(Account.email == normalized))
        if account is None:
            return 0

        now = self._now()
        account.status = "disabled"
        account.updated_at = now
        active_sessions = self._session.scalars(
            select(AccountSession).where(
                AccountSession.account_id == account.id, AccountSession.revoked_at.is_(None)
            )
        ).all()
        for session in active_sessions:
            session.revoked_at = now
            session.updated_at = now
        return len(active_sessions)
