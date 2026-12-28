"""Alembic environment: reads MIGRATOR_DATABASE_URL from the environment only."""

from __future__ import annotations

import os

from alembic import context

from mediflow.core.base import Base
from mediflow.core.db import assert_mediflow_database, create_engine_from_url
from mediflow.modules.identity import models as identity_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    # Alembic's own logging config (never logs connection URLs at INFO).
    from logging.config import fileConfig

    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    database_url = os.environ.get("MIGRATOR_DATABASE_URL")
    if not database_url:
        raise RuntimeError("MIGRATOR_DATABASE_URL is required for Alembic")
    assert_mediflow_database(database_url)
    return database_url


def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine_from_url(get_database_url())
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
