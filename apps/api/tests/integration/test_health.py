import logging
import re

import pytest
from fastapi.testclient import TestClient

from mediflow.core.config import Settings
from mediflow.main import create_app

pytestmark = pytest.mark.integration


def test_health_reports_ok_when_dependencies_are_available(settings: Settings) -> None:
    app = create_app(settings)

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mysql": "ok", "redis": "ok"}


def test_health_reports_degraded_when_dependencies_are_unavailable() -> None:
    broken = Settings(
        app_name="MediFlow",
        app_env="test",
        log_level="INFO",
        api_host="127.0.0.1",
        api_port=8000,
        database_url="mysql+pymysql://bad:bad@127.0.0.1:1/bad",
        migrator_database_url="mysql+pymysql://bad:bad@127.0.0.1:1/bad",
        redis_url="redis://:bad@127.0.0.1:1/0",
        app_encryption_key="a" * 64,
    )
    app = create_app(broken)

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "mysql": "unavailable",
        "redis": "unavailable",
    }


def test_health_logs_exception_class_names_only(caplog: pytest.LogCaptureFixture) -> None:
    broken = Settings(
        app_name="MediFlow",
        app_env="test",
        log_level="INFO",
        api_host="127.0.0.1",
        api_port=8000,
        database_url="mysql+pymysql://secret-user:secret-pass@127.0.0.1:1/bad",
        migrator_database_url="mysql+pymysql://secret-user:secret-pass@127.0.0.1:1/bad",
        redis_url="redis://:secret-pass@127.0.0.1:1/0",
        app_encryption_key="a" * 64,
    )
    app = create_app(broken)

    with caplog.at_level(logging.WARNING, logger="mediflow.core.health"):
        with TestClient(app) as client:
            response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "mysql": "unavailable",
        "redis": "unavailable",
    }
    messages = [record.getMessage() for record in caplog.records]
    assert any(
        re.fullmatch(r"mysql health check failed: [A-Za-z_][A-Za-z0-9_]*", m) for m in messages
    )
    assert any(
        re.fullmatch(r"redis health check failed: [A-Za-z_][A-Za-z0-9_]*", m) for m in messages
    )
    combined = "\n".join(messages) + response.text
    assert "secret-pass" not in combined
    assert "secret-user" not in combined
    assert "Traceback" not in combined
