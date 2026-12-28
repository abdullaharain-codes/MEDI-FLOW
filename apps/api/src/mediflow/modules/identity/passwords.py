"""Password breach checking via the HIBP range API with SHA-1 k-anonymity."""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from http.client import HTTPException

from mediflow.core.errors import ServiceUnavailable

HIBP_RANGE_URL = "https://api.pwnedpasswords.com/range"
HIBP_TIMEOUT_SECONDS = 5
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_USER_AGENT = "MediFlow-API"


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
