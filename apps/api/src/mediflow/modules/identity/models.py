"""Identity and outbox tables (SRS 10.2, 10.6; P0.3 part A foundation)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from mediflow.core.base import (
    BIGINT_UNSIGNED,
    TABLE_OPTIONS,
    UTC_DATETIME_6,
    Base,
    ChangeableMixin,
    CreatedAtMixin,
    IdMixin,
    PublicIdMixin,
    UpdatedAtMixin,
)


class Account(IdMixin, PublicIdMixin, ChangeableMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("type IN ('staff', 'patient')", name="type"),
        CheckConstraint("status IN ('invited', 'active', 'disabled')", name="status"),
        CheckConstraint("failed_count >= 0", name="failed_count_non_negative"),
        TABLE_OPTIONS,
    )

    type: Mapped[str] = mapped_column(String(16), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="invited")
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTC_DATETIME_6, nullable=True)


class MfaDevice(IdMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "mfa_devices"

    account_id: Mapped[int] = mapped_column(
        BIGINT_UNSIGNED, ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    encrypted_secret: Mapped[str] = mapped_column(String(512), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME_6, nullable=True)
    last_used_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class RecoveryCode(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "recovery_codes"

    account_id: Mapped[int] = mapped_column(
        BIGINT_UNSIGNED, ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME_6, nullable=True)


class Session(IdMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "sessions"

    account_id: Mapped[int] = mapped_column(
        BIGINT_UNSIGNED, ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    active_branch_id: Mapped[int | None] = mapped_column(BIGINT_UNSIGNED, nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(UTC_DATETIME_6, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTC_DATETIME_6, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME_6, nullable=True)


class AuthToken(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "auth_tokens"
    __table_args__ = (
        CheckConstraint("purpose IN ('invite', 'reset')", name="purpose"),
        TABLE_OPTIONS,
    )

    account_id: Mapped[int] = mapped_column(
        BIGINT_UNSIGNED, ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTC_DATETIME_6, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME_6, nullable=True)


class OutboxEvent(IdMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        TABLE_OPTIONS,
    )

    type: Mapped[str] = mapped_column(String(64), nullable=False)
    encrypted_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME_6, nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME_6, nullable=True)
