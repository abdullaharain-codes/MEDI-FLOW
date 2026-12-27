"""One error response builder for the SRS 11.2 format."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from mediflow.core.errors import (
    DomainError,
    HttpError,
    InternalError,
    NotFound,
    PermissionDenied,
    RateLimited,
    SessionExpired,
    ValidationFailed,
)
from mediflow.core.request_id import REQUEST_ID_HEADER, get_request_id

logger = logging.getLogger("mediflow.errors")

_SAFE_FIELD_MESSAGES: dict[str, str] = {
    "missing": "This field is required.",
    "string_too_short": "Value is too short.",
    "string_too_long": "Value is too long.",
    "int_parsing": "Must be a whole number.",
    "int_type": "Must be a whole number.",
    "float_parsing": "Must be a number.",
    "decimal_parsing": "Must be a valid amount.",
    "bool_parsing": "Must be true or false.",
    "datetime_parsing": "Must be a valid date and time.",
    "date_parsing": "Must be a valid date.",
    "enum": "Value is not one of the allowed options.",
    "greater_than_equal": "Value is below the minimum.",
    "less_than_equal": "Value is above the maximum.",
    "string_pattern_mismatch": "Format is invalid.",
    "value_error": "Invalid value.",
}

_HTTP_STATUS_TO_ERROR: dict[int, type[DomainError]] = {
    400: ValidationFailed,
    401: SessionExpired,
    403: PermissionDenied,
    404: NotFound,
    422: ValidationFailed,
    429: RateLimited,
}


def error_response(
    request: Request,
    *,
    code: str,
    message: str,
    status_code: int,
    fields: dict[str, str] | None = None,
) -> JSONResponse:
    """Build the single SRS 11.2 error shape: code, safe message, request_id, fields?."""

    request_id = getattr(request.state, "request_id", None) or get_request_id()
    payload: dict[str, object] = {
        "code": code,
        "message": message,
        "request_id": request_id,
    }
    if fields:
        payload["fields"] = fields
    return JSONResponse(
        status_code=status_code,
        content=payload,
        headers={REQUEST_ID_HEADER: request_id},
    )


async def domain_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    return error_response(
        request,
        code=exc.code,
        message=exc.message,
        status_code=exc.status_code,
        fields=exc.fields,
    )


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields: dict[str, str] = {}
    for error in exc.errors():
        location = ".".join(str(part) for part in error.get("loc", ()) if part != "body")
        key = location or "request"
        error_type = str(error.get("type", ""))
        fields[key] = _SAFE_FIELD_MESSAGES.get(error_type, "Invalid value.")
    return error_response(
        request,
        code=ValidationFailed.code,
        message=ValidationFailed.message,
        status_code=ValidationFailed.status_code,
        fields=fields,
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    error = _HTTP_STATUS_TO_ERROR.get(exc.status_code)
    if error is not None:
        return error_response(
            request,
            code=error.code,
            message=error.message,
            status_code=error.status_code,
        )
    fallback = HttpError(exc.status_code)
    return error_response(
        request,
        code=fallback.code,
        message=fallback.message,
        status_code=exc.status_code,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Log only the exception class and request ID; never the message, SQL or traceback.
    logger.error(
        "unhandled error: %s",
        type(exc).__name__,
        extra={"request_id": getattr(request.state, "request_id", None) or get_request_id()},
    )
    return error_response(
        request,
        code=InternalError.code,
        message=InternalError.message,
        status_code=InternalError.status_code,
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
