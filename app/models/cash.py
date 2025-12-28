# app/models/cash.py
from datetime import datetime, date
from sqlalchemy import Column, Integer, Float, String, Date, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base import Base


class CashExpense(Base):
    __tablename__ = "cash_expenses"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)

    # Date de la dépense (jour)
    expense_date = Column(Date, nullable=False, index=True)

    amount = Column(Float, nullable=False)
    currency = Column(String, nullable=False, default="EUR")

    # optionnel mais utile pour catégoriser (courses, resto, etc.)
    category_key = Column(String, nullable=True)

    # description libre : "resto avec amis", "courses marché", etc.
    description = Column(String, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="cash_expenses")