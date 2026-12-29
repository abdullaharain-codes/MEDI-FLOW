"""Password breach checking via the HIBP range API with SHA-1 k-anonymity."""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from http.client import HTTPException

from mediflow.core.errors import ServiceUnavailable, ValidationFailed
from mediflow.core.security import hash_password

HIBP_RANGE_URL = "https://api.pwnedpasswords.com/range"
HIBP_TIMEOUT_SECONDS = 5
MAX_PASSWORD_LENGTH = 128
MIN_PASSWORD_LENGTH = 12

PASSWORD_LENGTH_MESSAGE = "Password must be between 12 and 128 characters."
BREACHED_PASSWORD_MESSAGE = "This password has appeared in a known data breach. Choose another."

_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_USER_AGENT = "MediFlow-API"


def validate_password_length(password: str) -> None:
    """Enforce only 12 to 128 characters (no composition rules)."""

    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValidationFailed(fields={"password": PASSWORD_LENGTH_MESSAGE})


def validate_new_password(password: str, breach_checker: BreachChecker) -> str:
    """Shared length + HIBP breach policy returning an Argon2id hash; runs before SQL."""

    validate_password_length(password)
    if breach_checker.is_breached(password):
        raise ValidationFailed(fields={"password": BREACHED_PASSWORD_MESSAGE})
    return hash_password(password)


class BreachChecker(ABC):
    """Interface for known-breach password checks; tests inject a fake."""

    @abstractmethod
    def is_breached(self, password: str) -> bool:
        """Return True if breached, False if not; raise ServiceUnavailable if unreachable."""


class HibpBreachChecker(BreachChecker):
    """Queries HIBP range API with only the first 5 SHA-1 hex chars (k-anonymity)."""

    def __init__(
        self,
        *,
        base_url: str = HIBP_RANGE_URL,
        timeout_seconds: float = HIBP_TIMEOUT_SECONDS,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    def is_breached(self, password: str) -> bool:
        digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
        prefix, suffix = digest[:5], digest[5:]
        request = urllib.request.Request(
            f"{self._base_url}/{prefix}",
            headers={"User-Agent": _USER_AGENT},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_seconds) as response:
                if response.status != 200:
                    raise ServiceUnavailable()
                body = response.read(_MAX_RESPONSE_BYTES)
        except ServiceUnavailable:
            raise
        except (OSError, HTTPException) as exc:
            # Covers HTTPError (4xx/5xx), URLError, connection resets and socket timeouts.
            # Never include the exception message, URL or hash in errors or logs.
            raise ServiceUnavailable() from exc

        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ServiceUnavailable() from exc

        for line in text.splitlines():
            candidate, separator, _count = line.strip().partition(":")
            if separator and candidate.upper() == suffix:
                return True
        return False
