"""SQLAlchemy engine creation and safe test-database URL derivation."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url

from mediflow.core.config import Settings

TEST_DATABASE_NAME = "mediflow_test"
ALLOWED_MIGRATOR_DATABASES = frozenset({"mediflow", TEST_DATABASE_NAME})


def create_db_engine(settings: Settings) -> Engine:
    """Create a synchronous SQLAlchemy engine.

    SQLAlchemy is used with PyMySQL (sync) per architecture; no raw SQL strings.
    """

    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        future=True,
    )


def create_engine_from_url(database_url: str) -> Engine:
    """Create an engine for a specific migrator or test URL."""

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        future=True,
    )


def database_name(database_url: str) -> str | None:
    return make_url(database_url).database


def derive_test_migrator_url(migrator_url: str, test_database: str = TEST_DATABASE_NAME) -> str:
    """Point a migrator URL at the isolated test database only.

    MIGRATOR_DATABASE_URL targets the dev database; tests must never run DDL,
    migrations or grants against it.
    """

    if test_database != TEST_DATABASE_NAME:
        raise ValueError(f"Refusing to derive a migrator URL for database {test_database!r}")
    url = make_url(migrator_url)
    if url.database is None:
        raise ValueError("MIGRATOR_DATABASE_URL must name a database")
    return url.set(database=test_database).render_as_string(hide_password=False)


def assert_mediflow_database(database_url: str) -> str:
    """Guard grants and DDL so they only ever target the two local MediFlow DBs."""

    name = database_name(database_url)
    if name not in ALLOWED_MIGRATOR_DATABASES:
        raise ValueError(f"Refusing to modify database {name!r}")
    return name
