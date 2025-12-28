# app/models/banking.py
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    String,
    Boolean,
    DateTime,
    ForeignKey,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class TimestampMixin:
    """Ajoute created_at / updated_at à toutes les tables qui en héritent."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class BankConnection(Base, TimestampMixin):
    """
    Représente le lien entre un utilisateur et un agrégateur bancaire (Tink, Bridge, etc.)
    """

    __tablename__ = "bank_connections"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    provider: Mapped[str] = mapped_column(String(50), nullable=False)  # ex: "tink"
    provider_connection_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="active",  # active / revoked / error
        nullable=False,
    )

    last_synced_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # ✅ Pour pouvoir synchroniser sans repasser par Tink Link
    # (⚠️ à chiffrer plus tard)
    provider_access_token: Mapped[Optional[str]] = mapped_column(
        String(2048),
        nullable=True,
    )
    provider_refresh_token: Mapped[Optional[str]] = mapped_column(
        String(2048),
        nullable=True,
    )
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # ✅ Eviter double sync concurrent (webhook + refresh)
    sync_in_progress: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_sync_started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relations
    user: Mapped["User"] = relationship(back_populates="bank_connections")
    accounts: Mapped[list["BankAccount"]] = relationship(
        back_populates="bank_connection",
        cascade="all, delete-orphan",
    )


class BankAccount(Base, TimestampMixin):
    __tablename__ = "bank_accounts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bank_connection_id: Mapped[int] = mapped_column(
        ForeignKey("bank_connections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    external_account_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    institution_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    iban_masked: Mapped[Optional[str]] = mapped_column(String(34), nullable=True)

    currency: Mapped[str] = mapped_column(String(3), default="EUR", nullable=False)

    account_type: Mapped[str] = mapped_column(
        String(50),
        default="checking",
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    current_balance: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    available_balance: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)

    user: Mapped["User"] = relationship(back_populates="accounts")
    bank_connection: Mapped["BankConnection"] = relationship(back_populates="accounts")
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )


class Transaction(Base, TimestampMixin):
    __tablename__ = "transactions"

    __table_args__ = (
        # ✅ anti-doublons robuste (idempotence)
        UniqueConstraint("user_id", "external_transaction_id", name="uq_tx_user_external_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("bank_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    external_transaction_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
    )

    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="EUR", nullable=False)

    description: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    raw_category: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    booking_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    value_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    is_pending: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship(back_populates="transactions")
    account: Mapped["BankAccount"] = relationship(back_populates="transactions")