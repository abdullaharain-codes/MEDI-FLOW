"""Unit tests for HIBP k-anonymity breach checker; network is never used."""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
from email.message import Message
from types import TracebackType
from typing import cast

import pytest

from mediflow.core.errors import ServiceUnavailable
from mediflow.modules.identity.passwords import BreachChecker, HibpBreachChecker

pytestmark = pytest.mark.unit


class _FakeResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def read(self, _limit: int = -1) -> bytes:
        return self._body

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None


@pytest.fixture(autouse=True)
def _forbid_real_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def _blocked(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Real network access is forbidden in unit tests")

    monkeypatch.setattr(urllib.request, "urlopen", _blocked)


def test_hibp_sends_only_first_five_sha1_hex_chars_and_timeout_5(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    password = "Correct Horse Battery Staple 42!"
    digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    seen: list[tuple[str, float | None, dict[str, str]]] = []

    def fake_urlopen(
        request: urllib.request.Request, *, timeout: float | None = None
    ) -> _FakeResponse:
        seen.append((request.full_url, timeout, dict(request.header_items())))
        body = (f"{suffix.lower()}:12345\r\nAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA:1\r\n\r\n").encode(
            "ascii"
        )
        return _FakeResponse(body)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    checker = HibpBreachChecker()
    assert isinstance(checker, BreachChecker)

    assert checker.is_breached(password) is True
    assert len(seen) == 1
    url, timeout, headers = seen[0]
    assert url == f"https://api.pwnedpasswords.com/range/{prefix}"
    assert url.rsplit("/", 1)[1] == prefix and len(prefix) == 5
    assert suffix not in url
    assert digest not in url
    assert password not in url
    assert timeout == 5
    headers_lower = {key.lower(): value for key, value in headers.items()}
    assert headers_lower.get("user-agent")


def test_hibp_returns_false_when_suffix_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    password = "UnbreachedPassphrase987!"
    digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
    suffix = digest[5:]
    different = "0" * 35 if suffix != "0" * 35 else "1" * 35

    def fake_urlopen(
        request: urllib.request.Request, *, timeout: float | None = None
    ) -> _FakeResponse:
        return _FakeResponse(f"{different}:42\n".encode("ascii"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert HibpBreachChecker().is_breached(password) is False


@pytest.mark.parametrize(
    "failure",
    [
        urllib.error.URLError("connection refused"),
        urllib.error.HTTPError(
            "https://example.invalid",
            503,
            "Unavailable",
            cast("Message[str, str]", Message()),
            None,
        ),
        urllib.error.HTTPError(
            "https://example.invalid", 429, "Too Many", cast("Message[str, str]", Message()), None
        ),
        TimeoutError("timed out"),
        ConnectionError("reset by peer"),
    ],
)
def test_hibp_network_and_http_failures_raise_service_unavailable(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    password = "SensitivePassword-DoNotLeak-123"

    def failing_urlopen(
        request: urllib.request.Request, *, timeout: float | None = None
    ) -> _FakeResponse:
        raise failure

    monkeypatch.setattr(urllib.request, "urlopen", failing_urlopen)
    with pytest.raises(ServiceUnavailable) as exc_info:
        HibpBreachChecker().is_breached(password)
    assert exc_info.type is ServiceUnavailable
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "SERVICE_UNAVAILABLE"
    assert password not in str(exc_info.value)


def test_hibp_non_200_status_and_bad_body_raise_service_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def status_503(
        request: urllib.request.Request, *, timeout: float | None = None
    ) -> _FakeResponse:
        return _FakeResponse(b"unavailable", status=503)

    monkeypatch.setattr(urllib.request, "urlopen", status_503)
    with pytest.raises(ServiceUnavailable) as exc_info:
        HibpBreachChecker().is_breached("AnyPasswordLength12")
    assert exc_info.type is ServiceUnavailable
    assert exc_info.value.status_code == 503

    def bad_bytes(
        request: urllib.request.Request, *, timeout: float | None = None
    ) -> _FakeResponse:
        return _FakeResponse(b"\xff\xfe\xfa")

    monkeypatch.setattr(urllib.request, "urlopen", bad_bytes)
    with pytest.raises(ServiceUnavailable):
        HibpBreachChecker().is_breached("AnyPasswordLength12")


class _FakeBreachChecker(BreachChecker):
    def __init__(self, breached: bool) -> None:
        self._breached = breached

    def is_breached(self, password: str) -> bool:
        return self._breached


def test_breach_checker_interface_accepts_fake_implementation() -> None:
    fake: BreachChecker = _FakeBreachChecker(breached=True)
    assert fake.is_breached("anything") is True
