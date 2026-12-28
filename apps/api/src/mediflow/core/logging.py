"""Structured JSON logging with secret and patient-data redaction (SRS 11.5)."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any, TextIO

_SENSITIVE_KEY_PARTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authoriz",
    "cookie",
    "credential",
    "cnic",
    "mrn",
    "patient",
    "dob",
    "mobile",
    "phone",
    "email",
    "query",
    "body",
    "header",
)
_ALLOWED_EXTRA = (
    "request_id",
    "account_id",
    "branch",
    "endpoint",
    "status",
    "duration_ms",
)
_KEY_VALUE_SECRET = re.compile(
    r"(?i)\b(password|passwd|secret|token|authorization|cookie|cnic|mrn|phone|mobile|email|api[_-]?key)"
    r"\s*[:=]\s*(\S+)"
)
_BEARER_SECRET = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]+=*")
_CNIC = re.compile(r"\b(?:\d{5}-\d{7}-\d|\d{13})\b")


def redact_text(text: str) -> str:
    """Remove common secret and patient identifiers from a free-text log message."""

    scrubbed = _KEY_VALUE_SECRET.sub(r"\1=[REDACTED]", text)
    scrubbed = _BEARER_SECRET.sub("Bearer [REDACTED]", scrubbed)
    return _CNIC.sub("[REDACTED]", scrubbed)


class RedactingFilter(logging.Filter):
    """Sanitises log messages and extra fields before any handler sees them."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_text(record.getMessage())
        record.args = ()
        for key in list(record.__dict__):
            if key.lower().endswith("password") or any(
                part in key.lower() for part in _SENSITIVE_KEY_PARTS
            ):
                record.__dict__[key] = "[REDACTED]"
        # Never emit tracebacks, SQL or exception messages in structured logs.
        record.exc_info = None
        record.exc_text = None
        return True


class JsonFormatter(logging.Formatter):
    """Emits one JSON object per log record with only known safe fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat()
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in _ALLOWED_EXTRA:
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Configure root and uvicorn loggers; never reads settings or .env."""

    root = logging.getLogger()
    handler = next((h for h in root.handlers if isinstance(h, JsonHandler)), None)
    if handler is None:
        handler = JsonHandler()
        handler.setFormatter(JsonFormatter())
        handler.addFilter(RedactingFilter())
        root.addHandler(handler)
    else:
        if not any(isinstance(flt, RedactingFilter) for flt in handler.filters):
            handler.addFilter(RedactingFilter())
        handler.setFormatter(JsonFormatter())
    level_value = getattr(logging, level.upper(), logging.INFO)
    root.setLevel(level_value)

    # uvicorn.access logs query strings; disable it entirely.
    access = logging.getLogger("uvicorn.access")
    access.disabled = True
    access.handlers = []
    access.propagate = False

    # uvicorn and Celery worker/beat emit only our redacted JSON handler.
    for name in (
        "uvicorn",
        "uvicorn.error",
        "celery",
        "celery.worker",
        "celery.beat",
        "celery.task",
        "celery.app.trace",
    ):
        service_logger = logging.getLogger(name)
        service_logger.handlers = [handler]
        service_logger.propagate = False
        service_logger.setLevel(level_value)


class JsonHandler(logging.StreamHandler[TextIO]):
    """Stream handler marker for structured JSON logs on stdout."""

    def __init__(self) -> None:
        super().__init__(sys.stdout)
