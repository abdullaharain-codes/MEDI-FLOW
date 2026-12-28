from __future__ import annotations

import json
import logging
from io import StringIO

import pytest

from mediflow.core.logging import (
    JsonFormatter,
    JsonHandler,
    RedactingFilter,
    configure_logging,
    redact_text,
)

pytestmark = pytest.mark.unit


def test_redact_text_removes_secrets_and_patient_identifiers() -> None:
    raw = "password=SuperSecret123 token=abc.def bearer eyJhbGciOiJIUzI1NiJ9 cnic=12345-6789012-3"
    result = redact_text(raw)
    assert "SuperSecret123" not in result
    assert "abc.def" not in result
    assert "eyJhbGciOiJIUzI1NiJ9" not in result
    assert "12345-6789012-3" not in result
    assert result.count("[REDACTED]") >= 4


def test_redacting_filter_scrubs_extra_fields_and_tracebacks() -> None:
    record = logging.LogRecord(
        "mediflow.test", logging.INFO, __file__, 1, "request completed", (), None
    )
    record.__dict__.update(password="hunter2", cnic="1234567890123", request_id="req-1")
    record.exc_info = (ValueError, ValueError("patient name from SQL"), None)

    assert RedactingFilter().filter(record) is True
    assert record.__dict__["password"] == "[REDACTED]"
    assert record.__dict__["cnic"] == "[REDACTED]"
    assert record.__dict__["request_id"] == "req-1"
    assert record.exc_info is None
    assert record.exc_text is None


def test_json_formatter_emits_only_allowlisted_fields() -> None:
    record = logging.LogRecord(
        "mediflow.request", logging.INFO, __file__, 1, "request completed", (), None
    )
    record.__dict__.update(
        request_id="req-1",
        endpoint="GET /api/v1/health",
        status=200,
        duration_ms=1.5,
        unexpected="must not appear",
    )

    payload = json.loads(JsonFormatter().format(record))
    assert payload["level"] == "INFO"
    assert payload["message"] == "request completed"
    assert payload["request_id"] == "req-1"
    assert payload["endpoint"] == "GET /api/v1/health"
    assert payload["status"] == 200
    assert payload["duration_ms"] == 1.5
    assert payload["time"].endswith("Z")
    assert "unexpected" not in payload


def test_child_logger_secret_redacted_and_percent_args_formatted() -> None:
    configure_logging("INFO")
    handler = next(h for h in logging.getLogger().handlers if isinstance(h, JsonHandler))
    original_stream = handler.stream
    output = StringIO()
    handler.setStream(output)
    try:
        logging.getLogger("mediflow.request.child").info(
            "password=%s for user %s", "SuperSecret123", "alice"
        )
    finally:
        handler.setStream(original_stream)

    line = output.getvalue().strip()
    payload = json.loads(line)
    assert payload["logger"] == "mediflow.request.child"
    assert payload["message"] == "password=[REDACTED] for user alice"
    assert "SuperSecret123" not in line
    assert any(isinstance(flt, RedactingFilter) for flt in handler.filters)
    assert not any(isinstance(flt, RedactingFilter) for flt in logging.getLogger().filters)


def test_uvicorn_loggers_use_only_redacted_json_handler() -> None:
    configure_logging("INFO")
    access = logging.getLogger("uvicorn.access")
    assert access.disabled is True
    assert access.handlers == []
    for name in ("uvicorn", "uvicorn.error"):
        uv_logger = logging.getLogger(name)
        assert len(uv_logger.handlers) == 1
        assert isinstance(uv_logger.handlers[0], JsonHandler)
        assert any(isinstance(flt, RedactingFilter) for flt in uv_logger.handlers[0].filters)
        assert uv_logger.propagate is False


def test_celery_worker_and_beat_loggers_use_only_redacted_json_handler() -> None:
    configure_logging("INFO")
    for name in ("celery", "celery.worker", "celery.beat", "celery.task", "celery.app.trace"):
        celery_logger = logging.getLogger(name)
        assert len(celery_logger.handlers) == 1
        assert isinstance(celery_logger.handlers[0], JsonHandler)
        assert any(isinstance(flt, RedactingFilter) for flt in celery_logger.handlers[0].filters)
        assert celery_logger.propagate is False
