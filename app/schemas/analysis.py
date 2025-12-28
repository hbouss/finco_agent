from typing import List, Literal, Optional
from pydantic import BaseModel


class EnvelopeAnalysis(BaseModel):
    envelope_id: int
    name: str
    category_key: str
    planned_amount: float
    spent_amount: float
    status: Literal["ok", "warning", "over"]
    delta: float  # planned - spent
    delta_percentage: float  # % du budget consommé (0-100)


class CashSummary(BaseModel):
    """Petit résumé des dépenses cash du mois, pour le coach IA."""

    # Montant total dépensé en cash sur le mois
    total_cash_month: float

    # Part du cash dans le total dépensé (en %, ex: 12.5)
    cash_share_of_spent: float

    # Moyenne par jour où il y a eu au moins une dépense cash
    avg_cash_per_day: float

    # Nombre de journées 'lourdes' en cash, au-dessus d'un certain seuil
    heavy_cash_days: int

    # Catégorie principale de cash (ex : 'groceries', 'leisure', etc.)
    top_cash_category: Optional[str] = None

class BudgetAnalysis(BaseModel):
    budget_id: int
    year: int
    month: int
    currency: str
    total_planned: float
    total_spent: float
    total_delta: float
    status: Literal["ok", "warning", "over"]
    envelopes: List[EnvelopeAnalysis]
    suggestions: List[str]
    # ➕ nouveau bloc
    cash_summary: Optional[CashSummary] = None

class CashSummary(BaseModel):
    total_cash_month: float
    cash_share_of_spent: float  # en % (0-100)
    avg_cash_per_day: float
    top_cash_category: Optional[str] = None
    heavy_cash_days: int  # nombre de jours avec forte utilisation de cash