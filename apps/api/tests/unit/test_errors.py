from __future__ import annotations

import asyncio

import pytest
from fastapi import Request
from fastapi.responses import JSONResponse

from mediflow.core.errors import (
    DomainError,
    DuplicateReference,
    InsufficientStock,
    InternalError,
    InvalidCredentials,
    InvalidTransition,
    NotFound,
    PermissionDenied,
    RateLimited,
    ServiceUnavailable,
    SessionExpired,
    ShiftNotOpen,
    SlotTaken,
    StaleVersion,
    ValidationFailed,
)
from mediflow.core.exception_handlers import domain_error_handler, error_response

pytestmark = pytest.mark.unit

ERROR_CASES: list[tuple[type[DomainError], int, str]] = [
    (ValidationFailed, 422, "VALIDATION_FAILED"),
    (SessionExpired, 401, "SESSION_EXPIRED"),
    (InvalidCredentials, 401, "INVALID_CREDENTIALS"),
    (PermissionDenied, 403, "PERMISSION_DENIED"),
    (NotFound, 404, "NOT_FOUND"),
    (SlotTaken, 409, "SLOT_TAKEN"),
    (StaleVersion, 409, "STALE_VERSION"),
    (DuplicateReference, 409, "DUPLICATE_REFERENCE"),
    (ShiftNotOpen, 422, "SHIFT_NOT_OPEN"),
    (InsufficientStock, 422, "INSUFFICIENT_STOCK"),
    (InvalidTransition, 422, "INVALID_TRANSITION"),
    (RateLimited, 429, "RATE_LIMITED"),
    (ServiceUnavailable, 503, "SERVICE_UNAVAILABLE"),
    (InternalError, 500, "INTERNAL_ERROR"),
]


@pytest.mark.parametrize(("error_type", "status", "code"), ERROR_CASES)
def test_domain_errors_map_to_srs_112(
    error_type: type[DomainError], status: int, code: str
) -> None:
    request = Request({"type": "http", "headers": [], "state": {"request_id": "req-123"}})
    response = asyncio.run(domain_error_handler(request, error_type()))

    assert isinstance(response, JSONResponse)
    assert response.status_code == status
    body = bytes(response.body).decode()
    assert '"code":"' + code + '"' in body
    assert '"request_id":"req-123"' in body
    assert '"fields"' not in body


def test_error_response_includes_safe_fields_only() -> None:
    request = Request({"type": "http", "headers": [], "state": {"request_id": "req-456"}})
    response = error_response(
        request,
        code="VALIDATION_FAILED",
        message=ValidationFailed.message,
        status_code=422,
        fields={"mobile": "Invalid value."},
    )
    assert response.status_code == 422
    assert '"fields":{"mobile":"Invalid value."}' in bytes(response.body).decode()
    assert "secret" not in bytes(response.body).decode()
