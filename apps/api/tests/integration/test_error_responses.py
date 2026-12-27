from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from io import StringIO

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from starlette.types import Message, Receive, Scope, Send

from mediflow.core.errors import SlotTaken
from mediflow.core.exception_handlers import register_exception_handlers
from mediflow.core.logging import JsonHandler, configure_logging
from mediflow.core.request_id import REQUEST_ID_HEADER, RequestContextMiddleware

pytestmark = pytest.mark.integration


class _ProbeInput(BaseModel):
    mobile: str = Field(min_length=5, pattern=r"^\+[0-9]+$")


def _build_probe_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    @app.get("/probe/ok")
    def ok(request: Request) -> dict[str, str]:
        request.state.account_id = 42
        request.state.branch = "B1"
        return {"status": "ok"}

    @app.post("/probe/validate")
    def validate(payload: _ProbeInput) -> dict[str, str]:
        return {"mobile": payload.mobile}

    @app.get("/probe/conflict")
    def conflict() -> dict[str, str]:
        raise SlotTaken()

    @app.get("/probe/crash")
    def crash() -> dict[str, str]:
        raise RuntimeError("SELECT cnic FROM patients WHERE password='SuperSecret123'")

    return app


@pytest.fixture
def probe_client() -> TestClient:
    return TestClient(_build_probe_app(), raise_server_exceptions=True)


@contextmanager
def _capture_handler_logs() -> Iterator[StringIO]:
    configure_logging("INFO")
    handler = next(h for h in logging.getLogger().handlers if isinstance(h, JsonHandler))
    original_stream = handler.stream
    stream = StringIO()
    handler.setStream(stream)
    try:
        yield stream
    finally:
        handler.setStream(original_stream)


def _json_logs(stream: StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def test_404_and_405_return_srs_112_format(probe_client: TestClient) -> None:
    expected = {404: "NOT_FOUND", 405: "HTTP_ERROR"}
    for method, path in (("GET", "/probe/missing"), ("PUT", "/probe/ok")):
        response = probe_client.request(method, path)
        body = response.json()
        assert response.status_code in expected
        assert body["code"] == expected[response.status_code]
        assert isinstance(body["message"], str) and body["message"]
        assert re.fullmatch(r"[A-Za-z0-9._-]{1,64}", body["request_id"])
        assert response.headers[REQUEST_ID_HEADER] == body["request_id"]


def test_request_id_is_generated_and_echoed(probe_client: TestClient) -> None:
    response = probe_client.get("/probe/ok", headers={REQUEST_ID_HEADER: "req-abc-123"})
    assert response.status_code == 200
    assert response.headers[REQUEST_ID_HEADER] == "req-abc-123"

    invalid = probe_client.get("/probe/ok", headers={REQUEST_ID_HEADER: "bad header value\n"})
    assert invalid.status_code == 200
    assert re.fullmatch(r"[0-9a-f-]{36}", invalid.headers[REQUEST_ID_HEADER])


def test_validation_error_returns_safe_fields_without_echoing_input(
    probe_client: TestClient,
) -> None:
    response = probe_client.post("/probe/validate", json={"mobile": "SuperSecret123"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_FAILED"
    assert "fields" in body and body["fields"]
    assert "SuperSecret123" not in response.text
    assert body["request_id"] == response.headers[REQUEST_ID_HEADER]


def test_domain_error_uses_single_handler(probe_client: TestClient) -> None:
    response = probe_client.get("/probe/conflict")
    assert response.status_code == 409
    assert response.json() == {
        "code": "SLOT_TAKEN",
        "message": SlotTaken.message,
        "request_id": response.headers[REQUEST_ID_HEADER],
    }


def test_unhandled_error_returns_no_internal_detail(probe_client: TestClient) -> None:
    with _capture_handler_logs() as stream:
        response = probe_client.get("/probe/crash")

    assert response.status_code == 500
    assert response.json() == {
        "code": "INTERNAL_ERROR",
        "message": "An unexpected error occurred.",
        "request_id": response.headers[REQUEST_ID_HEADER],
    }
    output = stream.getvalue()
    assert "SuperSecret123" not in response.text
    assert "SELECT" not in response.text
    assert "RuntimeError" not in response.text
    assert "unhandled error: RuntimeError" in output
    assert "SuperSecret123" not in output
    assert "SELECT" not in output
    assert "Traceback" not in output


def test_structured_logs_carry_request_context_without_secrets_or_patient_data(
    probe_client: TestClient,
) -> None:
    with _capture_handler_logs() as stream:
        ok_response = probe_client.get(
            "/probe/ok?password=SuperSecret123", headers={REQUEST_ID_HEADER: "req-log-1"}
        )
        # Unmatched route with a CNIC in the path and a secret in the query string.
        probe_client.get("/probe/patient/12345-6789012-3?token=abc123")

    logs = [entry for entry in _json_logs(stream) if entry.get("logger") == "mediflow.request"]
    assert len(logs) == 2
    first = logs[0]
    assert first["level"] == "INFO"
    assert first["request_id"] == "req-log-1"
    assert first["account_id"] == 42
    assert first["branch"] == "B1"
    assert first["endpoint"] == "GET /probe/ok"
    assert first["status"] == ok_response.status_code
    assert isinstance(first["duration_ms"], (int, float))
    assert "time" in first
    second = logs[1]
    assert second["endpoint"] == "GET"  # raw path with CNIC was never logged
    combined = stream.getvalue()
    assert "SuperSecret123" not in combined
    assert "12345-6789012-3" not in combined
    assert "abc123" not in combined
    assert "Traceback" not in combined


def test_exception_after_response_started_logs_class_without_second_response() -> None:
    async def failing_app(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"partial", "more_body": True})
        raise RuntimeError("SuperSecret123 after response started")

    scope: Scope = {
        "type": "http",
        "method": "GET",
        "path": "/probe/stream",
        "headers": [(b"x-request-id", b"req-stream-1")],
        "state": {},
    }
    messages: list[Message] = []

    async def send(message: Message) -> None:
        messages.append(message)

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    with _capture_handler_logs() as stream:
        asyncio.run(RequestContextMiddleware(failing_app)(scope, receive, send))

    assert [message["type"] for message in messages] == [
        "http.response.start",
        "http.response.body",
    ]
    assert messages[0]["status"] == 200
    assert messages[1]["body"] == b"partial"
    output = stream.getvalue()
    assert "error after response started: RuntimeError" in output
    assert "SuperSecret123" not in output
    assert "Traceback" not in output
