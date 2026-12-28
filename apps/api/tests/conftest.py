"""Pytest harness: single-command local runs, isolated mediflow_test only."""

from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text
from sqlalchemy.engine import Engine, make_url

from mediflow.core.config import Settings
from mediflow.core.db import (
    TEST_DATABASE_NAME,
    create_db_engine,
    create_engine_from_url,
    derive_test_migrator_url,
)
from mediflow.core.email import LocalEmailAdapter
from mediflow.core.grants import apply_grants
from mediflow.core.security import Crypto
from mediflow.main import create_app

_REPO_ROOT = Path(__file__).resolve().parents[3]
_API_ROOT = Path(__file__).resolve().parents[1]


def _load_local_env() -> None:
    """Load root .env into the test process; real environment variables win."""

    env_file = _REPO_ROOT / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip().strip('"').strip("'")
        if name and name not in os.environ:
            os.environ[name] = value


_load_local_env()

# Tests never use .env's placeholder key; each run generates its own 32-byte key.
_RUNTIME_ENCRYPTION_KEY = secrets.token_hex(32)
os.environ["APP_ENCRYPTION_KEY"] = _RUNTIME_ENCRYPTION_KEY


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        pytest.fail(f"Missing required environment variable for integration tests: {name}")
    return value


@pytest.fixture(scope="session")
def test_database_url() -> str:
    database_url = _require("TEST_DATABASE_URL")
    if make_url(database_url).database != TEST_DATABASE_NAME:
        pytest.fail("TEST_DATABASE_URL must point at mediflow_test only")
    return database_url


@pytest.fixture(scope="session")
def test_migrator_url() -> str:
    migrator_database = _require("MYSQL_TEST_DATABASE")
    if migrator_database != TEST_DATABASE_NAME:
        pytest.fail("MYSQL_TEST_DATABASE must be mediflow_test")
    # MIGRATOR_DATABASE_URL points to the dev database; derive the test URL.
    return derive_test_migrator_url(_require("MIGRATOR_DATABASE_URL"), migrator_database)


@pytest.fixture(scope="session")
def app_user() -> str:
    return os.environ.get("MYSQL_APP_USER", "mediflow_app")


@pytest.fixture(scope="session")
def settings(test_database_url: str, test_migrator_url: str) -> Settings:
    return Settings(
        app_name=os.environ.get("APP_NAME", "MediFlow"),
        app_env="test",
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
        api_host=os.environ.get("API_HOST", "127.0.0.1"),
        api_port=int(os.environ.get("API_PORT", "8000")),
        database_url=test_database_url,
        migrator_database_url=test_migrator_url,
        redis_url=_require("REDIS_URL"),
        app_encryption_key=_RUNTIME_ENCRYPTION_KEY,
        app_origin=os.environ.get("APP_ORIGIN", "http://localhost:3000"),
    )


@pytest.fixture(scope="session")
def db_engine(settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(settings)
    with engine.connect() as connection:
        current = connection.execute(text("SELECT DATABASE()")).scalar()
        if current != TEST_DATABASE_NAME:
            pytest.fail(f"Refusing to run tests against database {current!r}")
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def migrator_engine(test_migrator_url: str) -> Iterator[Engine]:
    if make_url(test_migrator_url).database != TEST_DATABASE_NAME:
        pytest.fail("Test migrator URL must point at mediflow_test only")
    engine = create_engine_from_url(test_migrator_url)
    with engine.connect() as connection:
        current = connection.execute(text("SELECT DATABASE()")).scalar()
        if current != TEST_DATABASE_NAME:
            pytest.fail(f"Refusing DDL/grants against database {current!r}")
    yield engine
    engine.dispose()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def redis_client(settings: Settings) -> Iterator[Redis]:
    client = Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2)
    yield client
    client.close()


@pytest.fixture(scope="session")
def crypto(settings: Settings) -> Crypto:
    return Crypto.from_hex(settings.app_encryption_key)


@pytest.fixture
def email_adapter(tmp_path: Path) -> LocalEmailAdapter:
    return LocalEmailAdapter(tmp_path / ".outbox")


def run_alembic(direction: str, target: str, migrator_url: str) -> None:
    """Run an Alembic upgrade or downgrade against mediflow_test only."""

    if make_url(migrator_url).database != TEST_DATABASE_NAME:
        pytest.fail("Refusing Alembic command against a database other than mediflow_test")
    previous = os.environ.get("MIGRATOR_DATABASE_URL")
    os.environ["MIGRATOR_DATABASE_URL"] = migrator_url
    try:
        config = Config(str(_API_ROOT / "alembic.ini"))
        if direction == "upgrade":
            command.upgrade(config, target)
        elif direction == "downgrade":
            command.downgrade(config, target)
        else:
            raise ValueError(f"Unsupported Alembic direction: {direction}")
    finally:
        if previous is None:
            os.environ.pop("MIGRATOR_DATABASE_URL", None)
        else:
            os.environ["MIGRATOR_DATABASE_URL"] = previous


@pytest.fixture(scope="session")
def migrated_test_db(
    test_migrator_url: str, migrator_engine: Engine, app_user: str
) -> Iterator[None]:
    """Apply migrations and grants to mediflow_test for integration tests."""

    run_alembic("upgrade", "head", test_migrator_url)
    apply_grants(migrator_engine, app_user)
    yield
