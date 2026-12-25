import os

import pytest

from mediflow.core.config import Settings


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        pytest.fail(f"Missing required environment variable for integration test: {name}")
    return value


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(
        app_name=os.environ.get("APP_NAME", "MediFlow"),
        app_env=os.environ.get("APP_ENV", "test"),
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
        api_host=os.environ.get("API_HOST", "127.0.0.1"),
        api_port=int(os.environ.get("API_PORT", "8000")),
        database_url=_require_env("TEST_DATABASE_URL"),
        redis_url=_require_env("REDIS_URL"),
    )
