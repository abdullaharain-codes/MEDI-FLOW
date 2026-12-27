from __future__ import annotations

import pytest

from mediflow.core.db import (
    assert_mediflow_database,
    database_name,
    derive_test_migrator_url,
)
from mediflow.core.grants import (
    AUDIT_TABLE_PRIVILEGES,
    EXCLUDED_TABLES,
    NORMAL_TABLE_PRIVILEGES,
    _quote_identifier,
    desired_privileges,
)

pytestmark = pytest.mark.unit


def test_desired_privileges_follow_least_privilege() -> None:
    assert desired_privileges("appointments") == NORMAL_TABLE_PRIVILEGES
    assert desired_privileges("audit_events") == AUDIT_TABLE_PRIVILEGES
    assert desired_privileges("audit_checkpoints") == AUDIT_TABLE_PRIVILEGES
    assert desired_privileges("alembic_version") == frozenset()
    assert EXCLUDED_TABLES == frozenset({"alembic_version"})


def test_derive_test_migrator_url_replaces_only_database() -> None:
    dev_url = "mysql+pymysql://user:s3cr3t@127.0.0.1:3307/mediflow"
    test_url = derive_test_migrator_url(dev_url)
    assert database_name(test_url) == "mediflow_test"
    assert "s3cr3t" in test_url
    assert "3307" in test_url
    assert assert_mediflow_database(test_url) == "mediflow_test"


def test_derive_test_migrator_url_rejects_other_database() -> None:
    with pytest.raises(ValueError, match="Refusing"):
        derive_test_migrator_url("mysql+pymysql://u:p@h/mediflow", "production")


def test_assert_mediflow_database_rejects_unknown_database() -> None:
    with pytest.raises(ValueError, match="Refusing"):
        assert_mediflow_database("mysql+pymysql://u:p@h/other_db")


def test_quote_identifier_rejects_injection() -> None:
    assert _quote_identifier("audit_events") == "`audit_events`"
    with pytest.raises(ValueError, match="Invalid SQL identifier"):
        _quote_identifier("mediflow_test`; DROP TABLE users; --")
