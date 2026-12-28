"""SQLAlchemy declarative base and shared column mixins per SRS 10.1."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Integer, MetaData, Numeric, String, TypeDecorator
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column
from sqlalchemy.types import TypeEngine


class UTCDateTime6(TypeDecorator[datetime]):
    """DATETIME(6) persisted as naive UTC, read back as aware UTC; naive writes rejected."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[datetime]:
        if dialect.name == "mysql":
            return dialect.type_descriptor(mysql.DATETIME(fsp=6))
        return dialect.type_descriptor(DateTime(timezone=True))

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
            raise ValueError("Naive datetime is not allowed; use a timezone-aware datetime")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is not None and value.tzinfo.utcoffset(value) is not None:
            return value.astimezone(UTC)
        return value.replace(tzinfo=UTC)


# MySQL-specific physical types, with portable SQLAlchemy types as the generic fallback.
BIGINT_UNSIGNED = BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")
UTC_DATETIME_6 = UTCDateTime6()
PUBLIC_ID_TYPE = String(26).with_variant(mysql.CHAR(26), "mysql")
MONEY_TYPE = Numeric(12, 2).with_variant(mysql.DECIMAL(12, 2), "mysql")
QUANTITY_TYPE = Numeric(12, 3).with_variant(mysql.DECIMAL(12, 3), "mysql")

NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "uk": "uq_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}
TABLE_OPTIONS: dict[str, Any] = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}


def utc_now() -> datetime:
    """Timezone-aware UTC timestamp for created_at and updated_at."""

    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    @declared_attr.directive
    def __table_args__(cls) -> tuple[Any, ...] | dict[str, Any]:  # noqa: N805
        return dict(TABLE_OPTIONS)


class IdMixin:
    """BIGINT UNSIGNED auto-increment primary key on every table."""

    id: Mapped[int] = mapped_column(BIGINT_UNSIGNED, primary_key=True, autoincrement=True)


class PublicIdMixin:
    """CHAR(26) unique public identifier for API-exposed records."""

    public_id: Mapped[str] = mapped_column(PUBLIC_ID_TYPE, unique=True, nullable=False)


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME_6, nullable=False, default=utc_now)


class UpdatedAtMixin:
    updated_at: Mapped[datetime] = mapped_column(
        UTC_DATETIME_6, nullable=False, default=utc_now, onupdate=utc_now
    )


class ChangeTrackingMixin:
    created_by: Mapped[int | None] = mapped_column(BIGINT_UNSIGNED, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(BIGINT_UNSIGNED, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class ChangeableMixin(CreatedAtMixin, UpdatedAtMixin, ChangeTrackingMixin):
    """All fields required on changeable tables (SRS 10.1)."""
