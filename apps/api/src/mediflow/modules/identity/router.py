"""HTTP endpoints for staff invite onboarding (IAM-01, IAM-02).

Router owns transaction commit/rollback and HTTP-only guards (Origin and Redis
per-IP rate limits). Business rules live in `onboarding.py` and `passwords.py`.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from redis import Redis
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mediflow.core.config import Settings
from mediflow.core.errors import PermissionDenied, RateLimited
from mediflow.core.security import Crypto
from mediflow.modules.identity.onboarding import OnboardingService
from mediflow.modules.identity.passwords import BreachChecker
from mediflow.modules.identity.schemas import (
    InviteAcceptRequest,
    InviteAcceptResponse,
    InviteVerifyRequest,
    InviteVerifyResponse,
)

INVITE_ROUTE_PREFIX = "/api/v1/auth/invite"
RATE_LIMIT_MAX_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 15 * 60

router = APIRouter(prefix="/auth/invite", tags=["auth"])


class InviteNoStoreMiddleware:
    """Adds Cache-Control: no-store to every response of the invite endpoints (even errors)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or not str(path).startswith(INVITE_ROUTE_PREFIX):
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


def get_db_session(request: Request) -> Iterator[Session]:
    engine: Engine = request.app.state.db_engine
    with Session(engine) as session:
        yield session


def _enforce_origin_and_rate_limit(request: Request, endpoint: str) -> None:
    settings: Settings = request.app.state.settings
    origin = request.headers.get("origin")
    if origin is None or origin != settings.app_origin:
        raise PermissionDenied()

    client_ip = request.client.host if request.client is not None else "unknown"
    key = f"mediflow:rate_limit:invite_{endpoint}:{client_ip}"
    redis_client: Redis = request.app.state.redis
    pipe = redis_client.pipeline(transaction=True)
    pipe.incr(key)
    pipe.expire(key, RATE_LIMIT_WINDOW_SECONDS, nx=True)
    results = pipe.execute()
    count = int(results[0])
    if count > RATE_LIMIT_MAX_REQUESTS:
        raise RateLimited()


@router.post("/accept", response_model=InviteAcceptResponse)
def accept_invite(
    payload: InviteAcceptRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
    breach_checker: Annotated[BreachChecker, Depends(get_breach_checker)],
) -> InviteAcceptResponse:
    _enforce_origin_and_rate_limit(request, "accept")
    settings: Settings = request.app.state.settings
    service = OnboardingService(session, Crypto.from_hex(settings.app_encryption_key))
    try:
        enrollment = service.accept_invite(payload.token, payload.password, breach_checker)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return InviteAcceptResponse(secret=enrollment.secret, otpauth_uri=enrollment.otpauth_uri)


@router.post("/verify", response_model=InviteVerifyResponse)
def verify_invite(
    payload: InviteVerifyRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> InviteVerifyResponse:
    _enforce_origin_and_rate_limit(request, "verify")
    settings: Settings = request.app.state.settings
    service = OnboardingService(session, Crypto.from_hex(settings.app_encryption_key))
    try:
        recovery_codes = service.verify_invite(payload.token, payload.code)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return InviteVerifyResponse(recovery_codes=recovery_codes)
