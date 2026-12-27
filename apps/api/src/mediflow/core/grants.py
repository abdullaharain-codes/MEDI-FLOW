"""Repeatable, least-privilege per-table grants for mediflow_app.

The init script grants database-level SELECT. This step ensures the missing
per-table privileges: INSERT, UPDATE, DELETE on normal tables and INSERT only
on audit tables. alembic_version is excluded and any write privilege on it is
revoked. GRANT is idempotent in MySQL (adds only missing privileges); excess
write privileges on audit tables and alembic_version are removed with
REVOKE IF EXISTS so repeated runs converge without errors.
"""

from __future__ import annotations

import argparse
import os
import re
from dataclasses import dataclass

from sqlalchemy import Engine, text

from mediflow.core.db import assert_mediflow_database, create_engine_from_url

_VALID_IDENTIFIER = re.compile(r"^[A-Za-z0-9_]+$")
AUDIT_TABLE_PREFIX = "audit_"
AUDIT_TABLES = frozenset({"audit_events", "audit_checkpoints"})
WRITE_PRIVILEGES = frozenset({"INSERT", "UPDATE", "DELETE"})
NORMAL_TABLE_PRIVILEGES = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE"})
AUDIT_TABLE_PRIVILEGES = frozenset({"SELECT", "INSERT"})
EXCLUDED_TABLES = frozenset({"alembic_version"})


@dataclass(frozen=True, slots=True)
class TableGrantAction:
    table: str
    granted: tuple[str, ...]
    revoked: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GrantsReport:
    database: str
    app_user: str
    actions: tuple[TableGrantAction, ...]


def desired_privileges(table: str) -> frozenset[str]:
    """Return the effective privileges mediflow_app should have on a table."""

    if table in EXCLUDED_TABLES:
        return frozenset()
    if table.startswith(AUDIT_TABLE_PREFIX) or table in AUDIT_TABLES:
        return AUDIT_TABLE_PRIVILEGES
    return NORMAL_TABLE_PRIVILEGES


def _quote_identifier(name: str) -> str:
    if not _VALID_IDENTIFIER.fullmatch(name):
        raise ValueError(f"Invalid SQL identifier: {name!r}")
    return f"`{name}`"


def apply_grants(engine: Engine, app_user: str = "mediflow_app") -> GrantsReport:
    """Converge mediflow_app's per-table privileges on every existing table."""

    if not _VALID_IDENTIFIER.fullmatch(app_user):
        raise ValueError(f"Invalid database user: {app_user!r}")
    database = assert_mediflow_database(str(engine.url.render_as_string(hide_password=False)))
    db_ident = _quote_identifier(database)
    user_ident = f"'{app_user}'@'%'"

    with engine.begin() as connection:
        tables = [
            str(row[0])
            for row in connection.execute(
                text(
                    "SELECT TABLE_NAME FROM information_schema.tables "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE' "
                    "ORDER BY TABLE_NAME"
                )
            ).all()
        ]
        actions: list[TableGrantAction] = []
        for table in tables:
            table_ident = _quote_identifier(table)
            desired = desired_privileges(table)
            # Database-level SELECT is already granted by 01-init.sh; only the
            # missing write privileges are added by GRANT (idempotent in MySQL).
            to_grant = sorted(desired & WRITE_PRIVILEGES)
            to_revoke = sorted(WRITE_PRIVILEGES - desired)

            if to_grant:
                # Privilege names and identifiers are validated constants;
                # DDL privilege statements cannot use bound parameters.
                connection.execute(
                    text(f"GRANT {', '.join(to_grant)} ON {db_ident}.{table_ident} TO {user_ident}")
                )
            if to_revoke:
                connection.execute(
                    text(
                        f"REVOKE IF EXISTS {', '.join(to_revoke)} "
                        f"ON {db_ident}.{table_ident} FROM {user_ident}"
                    )
                )
            actions.append(TableGrantAction(table, tuple(to_grant), tuple(to_revoke)))

    return GrantsReport(database, app_user, tuple(actions))


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply MediFlow per-table grants.")
    parser.add_argument(
        "--database-url",
        default=os.environ.get("MIGRATOR_DATABASE_URL"),
        help="Migrator database URL (MIGRATOR_DATABASE_URL by default).",
    )
    parser.add_argument(
        "--app-user",
        default=os.environ.get("MYSQL_APP_USER", "mediflow_app"),
        help="Application database user (MYSQL_APP_USER by default).",
    )
    args = parser.parse_args()
    if not args.database_url:
        parser.error("MIGRATOR_DATABASE_URL is required")

    report = apply_grants(create_engine_from_url(args.database_url), args.app_user)
    for action in report.actions:
        granted = ",".join(action.granted) or "-"
        revoked = ",".join(action.revoked) or "-"
        print(f"{action.table}: granted={granted} revoked={revoked}")
    print(f"Grants applied to {report.database} for {report.app_user}.")


if __name__ == "__main__":
    main()
