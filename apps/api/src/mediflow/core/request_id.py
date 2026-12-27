"""Request ID propagation and structured request logging (SRS 11.5)."""

from __future__ import annotations

import logging
import re
import time
import uuid
from contextvars import ContextVar
from typing import cast

from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
logger = logging.getLogger("mediflow.request")


def get_request_id() -> str:
    return request_id_var.get()


def _extract_request_id(scope: Scope) -> str:
    headers = cast(list[tuple[bytes, bytes]], scope.get("headers", []))
    for name, value in headers:
        if name.lower() == b"x-request-id":
            candidate = value.decode("latin-1").strip()
            if _VALID_REQUEST_ID.fullmatch(candidate):
                return candidate
            break
    return str(uuid.uuid4())


def _endpoint(scope: Scope) -> str:
    # Use the matched route template, never the raw path, so no IDs or patient
    # data appear in logs. Unmatched routes are logged without a path.
    route = scope.get("route")
    route_path = getattr(route, "path", None)
    if isinstance(route_path, str):
        return f"{scope.get('method', 'HTTP')} {route_path}"
    return str(scope.get("method", "HTTP"))


def _state_field(scope: Scope, name: str) -> str | int | None:
    state = scope.get("state")
    if not isinstance(state, dict):
        return None
    value = state.get(name)
    if isinstance(value, (str, int)):
        return value
    return None


class RequestContextMiddleware:
    """Sets a request ID on state/context/response and logs one safe JSON line."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _extract_request_id(scope)
        token = request_id_var.set(request_id)
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        start = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                headers = MutableHeaders(message)
                headers[REQUEST_ID_HEADER] = request_id
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception as exc:
            if response_started:
                # The response is already on the wire; never send a second one.
                logger.error(
                    "error after response started: %s",
                    type(exc).__name__,
                    extra={"request_id": request_id},
                )
                return

            logger.error(
                "unhandled error: %s",
                type(exc).__name__,
                extra={"request_id": request_id},
            )
            # Lazy import avoids a circular dependency with exception_handlers.
            from fastapi.requests import Request

            from mediflow.core.errors import InternalError
            from mediflow.core.exception_handlers import error_response

            safe_500 = error_response(
                Request(scope),
                code=InternalError.code,
                message=InternalError.message,
                status_code=InternalError.status_code,
            )
            await safe_500(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 3)
            logger.info(
                "request completed",
                extra={
                    "request_id": request_id,
                    "account_id": _state_field(scope, "account_id"),
                    "branch": _state_field(scope, "branch"),
                    "endpoint": _endpoint(scope),
                    "status": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_var.reset(token)


class MutableHeaders:
    """Minimal ASGI response-header writer; avoids importing starlette.datastructures."""

    def __init__(self, message: Message) -> None:
        self.message = message

    def __setitem__(self, key: str, value: str) -> None:
        headers: list[tuple[bytes, bytes]] = list(self.message.get("headers", []))
        encoded_key = key.lower().encode("latin-1")
        headers = [(k, v) for k, v in headers if k.lower() != encoded_key]
        headers.append((encoded_key, value.encode("latin-1")))
        self.message["headers"] = headers
