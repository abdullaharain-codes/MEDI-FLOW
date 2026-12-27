from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError

from mediflow.core.config import Settings
from mediflow.core.db import create_engine_from_url
from mediflow.core.grants import apply_grants

pytestmark = pytest.mark.integration

_NORMAL_TABLE = "_tmp_grants_normal"
_AUDIT_TABLE = "audit__tmp_grants"


def _table_exists(engine: Engine, table: str) -> bool:
    with engine.connect() as connection:
        return bool(
            connection.execute(
                text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :table"
                ),
                {"table": table},
            ).scalar()
        )


def test_grants_are_repeatable_and_enforce_least_privilege(
    migrator_engine: Engine, settings: Settings, app_user: str
) -> None:
    created_alembic = False
    with migrator_engine.begin() as connection:
        if not _table_exists(migrator_engine, "alembic_version"):
            connection.execute(
                text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
            )
            created_alembic = True
        connection.execute(
            text(f"CREATE TABLE {_NORMAL_TABLE} (id INT PRIMARY KEY, note VARCHAR(20))")
        )
        connection.execute(
            text(f"CREATE TABLE {_AUDIT_TABLE} (id INT PRIMARY KEY, note VARCHAR(20))")
        )

    app_engine = create_engine_from_url(settings.database_url)
    try:
        first = apply_grants(migrator_engine, app_user)
        assert first.database == "mediflow_test"
        normal_action = next(action for action in first.actions if action.table == _NORMAL_TABLE)
        audit_action = next(action for action in first.actions if action.table == _AUDIT_TABLE)
        alembic_action = next(
            action for action in first.actions if action.table == "alembic_version"
        )
        assert set(normal_action.granted) == {"INSERT", "UPDATE", "DELETE"}
        assert normal_action.revoked == ()
        assert audit_action.granted == ("INSERT",)
        assert set(audit_action.revoked) == {"UPDATE", "DELETE"}
        assert alembic_action.granted == ()
        assert set(alembic_action.revoked) == {"INSERT", "UPDATE", "DELETE"}

        second = apply_grants(migrator_engine, app_user)
        assert second == first

        with app_engine.begin() as connection:
            # Normal table is fully writable by mediflow_app.
            connection.execute(text(f"INSERT INTO {_NORMAL_TABLE} (id, note) VALUES (1, 'a')"))
            connection.execute(text(f"UPDATE {_NORMAL_TABLE} SET note = 'b' WHERE id = 1"))
            connection.execute(text(f"DELETE FROM {_NORMAL_TABLE} WHERE id = 1"))
            # Audit table allows INSERT only (SELECT comes from DB-level grant).
            connection.execute(text(f"INSERT INTO {_AUDIT_TABLE} (id, note) VALUES (1, 'a')"))
            connection.execute(text(f"SELECT COUNT(*) FROM {_AUDIT_TABLE}")).scalar()
        with pytest.raises(DBAPIError):
            with app_engine.begin() as connection:
                connection.execute(text(f"UPDATE {_AUDIT_TABLE} SET note = 'b' WHERE id = 1"))
        with pytest.raises(DBAPIError):
            with app_engine.begin() as connection:
                connection.execute(text(f"DELETE FROM {_AUDIT_TABLE} WHERE id = 1"))
        with pytest.raises(DBAPIError):
            with app_engine.begin() as connection:
                connection.execute(text("INSERT INTO alembic_version (version_num) VALUES ('x')"))
        with app_engine.connect() as connection:
            connection.execute(text("SELECT COUNT(*) FROM alembic_version")).scalar()

        # Excess table-level privilege is removed with REVOKE IF EXISTS on re-run.
        with migrator_engine.begin() as connection:
            connection.execute(
                text(f"GRANT UPDATE ON mediflow_test.{_AUDIT_TABLE} TO '{app_user}'@'%'")
            )
        third = apply_grants(migrator_engine, app_user)
        assert third == first
        assert set(
            next(action for action in third.actions if action.table == _AUDIT_TABLE).revoked
        ) == {"UPDATE", "DELETE"}
        with pytest.raises(DBAPIError):
            with app_engine.begin() as connection:
                connection.execute(text(f"UPDATE {_AUDIT_TABLE} SET note = 'b' WHERE id = 1"))
    finally:
        app_engine.dispose()
        with migrator_engine.begin() as connection:
            connection.execute(text(f"DROP TABLE IF EXISTS {_NORMAL_TABLE}"))
            connection.execute(text(f"DROP TABLE IF EXISTS {_AUDIT_TABLE}"))
            if created_alembic:
                connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
