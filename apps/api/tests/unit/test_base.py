from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import CreateTable, ForeignKey
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, mapped_column

from mediflow.core.base import (
    BIGINT_UNSIGNED,
    MONEY_TYPE,
    NAMING_CONVENTION,
    QUANTITY_TYPE,
    UTC_DATETIME_6,
    Base,
    ChangeableMixin,
    IdMixin,
    PublicIdMixin,
    utc_now,
)

pytestmark = pytest.mark.unit


def test_base_declares_no_business_tables() -> None:
    # Check in a fresh interpreter: domain modules register their models on the
    # shared metadata when the whole test suite runs in one process.
    src = Path(__file__).resolve().parents[2] / "src"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import mediflow.core.base as b; print(len(b.Base.metadata.tables))",
        ],
        env={**os.environ, "PYTHONPATH": str(src)},
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "0"


def test_utc_now_is_timezone_aware() -> None:
    now = utc_now()
    assert isinstance(now, datetime)
    assert now.tzinfo is not None


def test_mixins_compile_to_srs_101_mysql_types() -> None:
    class ParentExample(Base):
        __tablename__ = "parent_example"
        id: Mapped[int] = mapped_column(BIGINT_UNSIGNED, primary_key=True)

    class ChildExample(Base, IdMixin, PublicIdMixin, ChangeableMixin):
        __tablename__ = "child_example"
        parent_id: Mapped[int] = mapped_column(
            BIGINT_UNSIGNED, ForeignKey("parent_example.id", ondelete="RESTRICT"), nullable=False
        )
        amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
        quantity: Mapped[Decimal] = mapped_column(QUANTITY_TYPE, nullable=False)

    child_table = Base.metadata.tables["child_example"]
    ddl = str(CreateTable(child_table).compile(dialect=mysql.dialect()))
    assert "id BIGINT UNSIGNED" in ddl
    assert "public_id CHAR(26)" in ddl
    assert "created_at DATETIME(6)" in ddl
    assert "updated_at DATETIME(6)" in ddl
    assert "version INTEGER" in ddl
    assert "created_by BIGINT UNSIGNED" in ddl
    assert "updated_by BIGINT UNSIGNED" in ddl
    assert "amount DECIMAL(12, 2)" in ddl
    assert "quantity DECIMAL(12, 3)" in ddl
    assert "ON DELETE RESTRICT" in ddl
    assert "UNIQUE (public_id)" in ddl
    assert child_table.kwargs["mysql_engine"] == "InnoDB"
    assert child_table.kwargs["mysql_charset"] == "utf8mb4"
    assert child_table.c.public_id.unique is True
    assert "%(table_name)s" in NAMING_CONVENTION["uk"]
    assert UTC_DATETIME_6 is not None
