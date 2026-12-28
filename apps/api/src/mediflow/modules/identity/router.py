"""HTTP endpoints for staff auth (IAM-01, IAM-02, IAM-04, IAM-05, SEC-04, SEC-07).

Router owns transaction commit/rollback and HTTP-only guards (Origin and Redis
per-IP rate limits). Business rules live in `auth.py`, `sessions.py`, `onboarding.py`.
`get_db_session` is re-exported for backward compatibility with existing tests.
"""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from redis import Redis
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mediflow.core.config import Settings
from mediflow.core.errors import InvalidCredentials, PermissionDenied, RateLimited
from mediflow.core.security import Crypto
from mediflow.modules.identity.auth import AuthService
from mediflow.modules.identity.dependencies import get_current_session, get_db_session
from mediflow.modules.identity.onboarding import OnboardingService
from mediflow.modules.identity.passwords import BreachChecker
from mediflow.modules.identity.schemas import (
    InviteAcceptRequest,
    InviteAcceptResponse,
    InviteVerifyRequest,
    InviteVerifyResponse,
    MeResponse,
    SignInRequest,
    SignInResponse,
)
from mediflow.modules.identity.sessions import (
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    CurrentSession,
    SessionService,
)

__all__ = [
    "AUTH_ROUTE_PREFIX",
    "RATE_LIMIT_MAX_REQUESTS",
    "RATE_LIMIT_WINDOW_SECONDS",
    "AuthNoStoreMiddleware",
    "get_breach_checker",
    "get_current_session",
    "get_db_session",
    "router",
]

AUTH_ROUTE_PREFIX = "/api/v1/auth"
RATE_LIMIT_MAX_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 15 * 60
SIGN_IN_RATE_LIMIT_MAX_REQUESTS = 30
SIGN_IN_RATE_LIMIT_WINDOW_SECONDS = 15 * 60

router = APIRouter(prefix="/auth", tags=["auth"])


class AuthNoStoreMiddleware:
    """Adds Cache-Control: no-store to every /api/v1/auth response (even errors)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = str(scope.get("path", ""))
        is_auth_path = path == AUTH_ROUTE_PREFIX or path.startswith(f"{AUTH_ROUTE_PREFIX}/")
        if scope["type"] != "http" or not is_auth_path:
            await self.app(scope, receive, send)
            return

        async def send_with_no_store(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != b"cache-control"
                ]
                headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_no_store)


def get_breach_checker(request: Request) -> BreachChecker:
    checker: BreachChecker = request.app.state.breach_checker
    return checker


def _enforce_origin(request: Request) -> None:
    settings: Settings = request.app.state.settings
    origin = request.headers.get("origin")
    if origin is None or origin != settings.app_origin:
        raise PermissionDenied()


def _enforce_ip_rate_limit(request: Request, bucket: str, max_requests: int) -> None:
    client_ip = request.client.host if request.client is not None else "unknown"
    key = f"mediflow:rate_limit:{bucket}:{client_ip}"
    redis_client: Redis = request.app.state.redis
    pipe = redis_client.pipeline(transaction=True)
    pipe.incr(key)
    pipe.expire(key, RATE_LIMIT_WINDOW_SECONDS, nx=True)
    results = pipe.execute()
    if int(results[0]) > max_requests:
        raise RateLimited()


@router.post("/invite/accept", response_model=InviteAcceptResponse)
def accept_invite(
    payload: InviteAcceptRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
    breach_checker: Annotated[BreachChecker, Depends(get_breach_checker)],
) -> InviteAcceptResponse:
    _enforce_origin(request)
    _enforce_ip_rate_limit(request, "invite_accept", RATE_LIMIT_MAX_REQUESTS)
    settings: Settings = request.app.state.settings
    service = OnboardingService(session, Crypto.from_hex(settings.app_encryption_key))
    try:
        enrollment = service.accept_invite(payload.token, payload.password, breach_checker)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return InviteAcceptResponse(secret=enrollment.secret, otpauth_uri=enrollment.otpauth_uri)


@router.post("/invite/verify", response_model=InviteVerifyResponse)
def verify_invite(
    payload: InviteVerifyRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> InviteVerifyResponse:
    _enforce_origin(request)
    _enforce_ip_rate_limit(request, "invite_verify", RATE_LIMIT_MAX_REQUESTS)
    settings: Settings = request.app.state.settings
    service = OnboardingService(session, Crypto.from_hex(settings.app_encryption_key))
    try:
        recovery_codes = service.verify_invite(payload.token, payload.code)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return InviteVerifyResponse(recovery_codes=recovery_codes)


@router.post("/sign-in", response_model=SignInResponse)
def sign_in(
    payload: SignInRequest,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
) -> SignInResponse:
    _enforce_origin(request)
    _enforce_ip_rate_limit(request, "sign_in", SIGN_IN_RATE_LIMIT_MAX_REQUESTS)
    settings: Settings = request.app.state.settings
    service = AuthService(
        session,
        Crypto.from_hex(settings.app_encryption_key),
        request.app.state.redis,
        settings.app_encryption_key,
    )
    try:
        result = service.sign_in(
            payload.email, payload.password, payload.code, payload.recovery_code
        )
        session.commit()
    except InvalidCredentials:
        # Commit failed_count, lock timestamps and lockout outbox rows despite 401.
        session.commit()
        raise
    except Exception:
        session.rollback()
        raise
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=result.raw_token,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )
    return SignInResponse(email=result.email, csrf_token=result.csrf_token)


@router.get("/me", response_model=MeResponse)
def me(current: Annotated[CurrentSession, Depends(get_current_session)]) -> MeResponse:
    return MeResponse(email=current.account.email, csrf_token=current.csrf_token)


@router.post("/sign-out")
def sign_out(
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    current: Annotated[CurrentSession, Depends(get_current_session)],
) -> dict[str, bool]:
    _enforce_origin(request)
    csrf_header = request.headers.get(CSRF_HEADER_NAME, "")
    if not csrf_header or not hmac.compare_digest(csrf_header, current.csrf_token):
        raise PermissionDenied()

    settings: Settings = request.app.state.settings
    try:
        SessionService(session, settings.app_encryption_key).revoke_session(current.session)
        session.commit()
    except Exception:
        session.rollback()
        raise
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=True,
        samesite="lax",
    )
    return {}
