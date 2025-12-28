from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    String,
    Integer,
    ForeignKey,
    Numeric,
    DateTime,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class TimestampMixin:
    """Même principe, on pourrait la factoriser, mais on la garde locale pour l'instant."""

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


class Budget(Base, TimestampMixin):
    """
    Budget mensuel global d'un utilisateur (sur lequel on rattache des enveloppes).
    """

    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-12

    currency: Mapped[str] = mapped_column(String(3), default="EUR", nullable=False)

    # Optionnels : info globales sur ce budget
    planned_income: Mapped[Optional[float]] = mapped_column(
        Numeric(14, 2),
        nullable=True,
    )

    # Relations
    user: Mapped["User"] = relationship(back_populates="budgets")
    envelopes: Mapped[list["Envelope"]] = relationship(
        back_populates="budget",
        cascade="all, delete-orphan",
    )

    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="budget",
        cascade="all, delete-orphan",
    )


class Envelope(Base, TimestampMixin):
    """
    Enveloppe budgétaire = catégorie avec un montant cible (restos, courses, loisirs…).
    """

    __tablename__ = "envelopes"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    budget_id: Mapped[int] = mapped_column(
        ForeignKey("budgets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)  # "Restos", "Courses"...
    category_key: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )  # ex: "food_outside", "groceries", "transport"

    planned_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)

    # Ces champs pourront être recalculés à partir des transactions, mais les stocker donne de la flexibilité
    spent_amount: Mapped[float] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Relations
    user: Mapped["User"] = relationship(back_populates="envelopes")
    budget: Mapped["Budget"] = relationship(back_populates="envelopes")