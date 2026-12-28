"""Reusable FastAPI dependencies for DB sessions and authenticated sessions."""

from __future__ import annotations

import hmac
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from mediflow.core.config import Settings
from mediflow.core.errors import PermissionDenied, SessionExpired
from mediflow.modules.identity.sessions import (
    CSRF_HEADER_NAME,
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


def require_csrf(
    request: Request,
    current: Annotated[CurrentSession, Depends(get_current_session)],
) -> CurrentSession:
    """Require exact Origin and matching X-CSRF-Token (constant-time on UTF-8 bytes).

    Encoding to UTF-8 bytes before compare_digest avoids TypeError (500) on
    non-ASCII header strings, returning PermissionDenied (403) instead.
    """

    settings: Settings = request.app.state.settings
    origin = request.headers.get("origin")
    if origin is None or origin != settings.app_origin:
        raise PermissionDenied()

    csrf_header = request.headers.get(CSRF_HEADER_NAME, "")
    if not hmac.compare_digest(csrf_header.encode("utf-8"), current.csrf_token.encode("utf-8")):
        raise PermissionDenied()
    return current
