"""Typed domain errors mapped to the SRS 11.2 error format.

Messages are class-level constants so no exception can echo client input,
SQL, secrets or patient data back to a caller.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for every expected business or transport error."""

    code: str = "INTERNAL_ERROR"
    status_code: int = 500
    message: str = "An unexpected error occurred."

    def __init__(self, *, fields: dict[str, str] | None = None) -> None:
        super().__init__(self.message)
        self.fields: dict[str, str] | None = dict(fields) if fields else None


class ValidationFailed(DomainError):
    code = "VALIDATION_FAILED"
    status_code = 422
    message = "The submitted data is invalid."


class SessionExpired(DomainError):
    code = "SESSION_EXPIRED"
    status_code = 401
    message = "Your session has expired. Please sign in again."


class InvalidCredentials(DomainError):
    code = "INVALID_CREDENTIALS"
    status_code = 401
    message = "Invalid email, password or verification code."


class PermissionDenied(DomainError):
    code = "PERMISSION_DENIED"
    status_code = 403
    message = "You are not allowed to perform this action."


class NotFound(DomainError):
    code = "NOT_FOUND"
    status_code = 404
    message = "The requested record was not found."


class SlotTaken(DomainError):
    code = "SLOT_TAKEN"
    status_code = 409
    message = "That slot is no longer available. Please choose another time."


class StaleVersion(DomainError):
    code = "STALE_VERSION"
    status_code = 409
    message = "This record was changed by someone else. Refresh and try again."


class DuplicateReference(DomainError):
    code = "DUPLICATE_REFERENCE"
    status_code = 409
    message = "A record with this reference already exists."


class ShiftNotOpen(DomainError):
    code = "SHIFT_NOT_OPEN"
    status_code = 422
    message = "The cashier shift is not open."


class InsufficientStock(DomainError):
    code = "INSUFFICIENT_STOCK"
    status_code = 422
    message = "There is not enough stock to complete this action."


class InvalidTransition(DomainError):
    code = "INVALID_TRANSITION"
    status_code = 422
    message = "This status change is not allowed."


class RateLimited(DomainError):
    code = "RATE_LIMITED"
    status_code = 429
    message = "Too many requests. Please wait and try again."


class ServiceUnavailable(DomainError):
    code = "SERVICE_UNAVAILABLE"
    status_code = 503
    message = "The service is temporarily unavailable. Please try again later."


class HttpError(DomainError):
    """Fallback for HTTP errors that are not domain rules."""

    code = "HTTP_ERROR"
    status_code = 400
    message = "The request could not be completed."

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__()


class InternalError(DomainError):
    code = "INTERNAL_ERROR"
    status_code = 500
    message = "An unexpected error occurred."
