# app/schemas/cash.py
from datetime import date, datetime
from typing import Optional, List

from pydantic import BaseModel, Field


class CashExpenseBase(BaseModel):
    expense_date: date
    amount: float = Field(..., gt=0)
    currency: str = "EUR"
    category_key: Optional[str] = None
    description: Optional[str] = None


class CashExpenseCreate(CashExpenseBase):
    """Payload quand l'utilisateur déclare une dépense cash."""
    pass

class CashExpenseUpdate(BaseModel):
    """Payload partiel pour mise à jour (tous les champs optionnels)."""
    expense_date: Optional[date] = None
    amount: Optional[float] = Field(None, gt=0)
    currency: Optional[str] = None
    category_key: Optional[str] = None
    description: Optional[str] = None


class CashExpenseRead(CashExpenseBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class DailyCashCheckStatus(BaseModel):
    date: date
    should_ask: bool
    already_answered: bool
    question: str
    total_cash_today: float = 0.0
    expenses: List[CashExpenseRead] = []