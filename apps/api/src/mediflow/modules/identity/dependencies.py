"""Reusable FastAPI dependencies for DB sessions and authenticated sessions."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from mediflow.core.config import Settings
from mediflow.core.errors import SessionExpired
from mediflow.modules.identity.sessions import (
    SESSION_COOKIE_NAME,
    CurrentSession,
    SessionService,
)


def get_db_session(request: Request) -> Iterator[Session]:
    engine: Engine = request.app.state.db_engine
    with Session(engine) as session:
        yield session


def get_current_session(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> CurrentSession:
    """Validate session cookie, update last_seen_at, and expose CSRF token.

    Reusable by any authenticated endpoint; raises SessionExpired (401) when
    missing, revoked, past 12h expiry, idle over 15 min, or account not active.
    """

    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise SessionExpired()
    settings: Settings = request.app.state.settings
    service = SessionService(session, settings.app_encryption_key)
    current = service.validate_session(raw_token)
    # Persist last_seen_at even for read-only endpoints such as GET /me.
    session.commit()
    return current
