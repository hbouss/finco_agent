from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Integer, ForeignKey, DateTime, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    budget_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("budgets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # ex: "budget_coach", "system"
    type: Mapped[str] = mapped_column(String(50), nullable=False, default="budget_coach")

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Optionnel : pour stocker un payload JSON (résumé analyse, etc.)
    # On pourrait utiliser JSON, mais pour SQLite on reste simple pour l’instant
    # et on ne le met pas encore.

    user: Mapped["User"] = relationship(back_populates="notifications")
    budget: Mapped[Optional["Budget"]] = relationship(back_populates="notifications")