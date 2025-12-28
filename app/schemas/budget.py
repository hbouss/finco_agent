from typing import Optional, List

from pydantic import BaseModel


class BudgetBase(BaseModel):
    year: int
    month: int
    currency: str = "EUR"
    planned_income: Optional[float] = None


class BudgetCreate(BudgetBase):
    pass


class BudgetUpdate(BaseModel):
    planned_income: Optional[float] = None


class BudgetRead(BudgetBase):
    id: int

    class Config:
        from_attributes = True


class EnvelopeBase(BaseModel):
    name: str
    category_key: Optional[str] = None
    planned_amount: float
    note: Optional[str] = None


class EnvelopeCreate(EnvelopeBase):
    pass


class EnvelopeUpdate(BaseModel):
    name: Optional[str] = None
    planned_amount: Optional[float] = None
    note: Optional[str] = None


class EnvelopeRead(EnvelopeBase):
    id: int
    spent_amount: float

    class Config:
        from_attributes = True


class BudgetWithEnvelopes(BudgetRead):
    envelopes: List[EnvelopeRead] = []