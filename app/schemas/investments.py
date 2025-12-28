# app/schemas/investments.py
from datetime import datetime
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, ConfigDict


AssetType = Literal[
    "financial",    # ETF, actions, crypto, etc.
    "real_estate",  # maison, appart, immeuble
    "vehicle",      # voiture, moto…
    "business",     # parts de société
    "other",        # bijoux, art, etc.
]

class InvestmentRiskProfile(BaseModel):
    code: Literal["conservative", "balanced", "aggressive"]
    label: str
    description: str


class InvestmentCapacity(BaseModel):
    can_invest: bool
    recommended_monthly_amount: float
    already_invested_this_month: float
    currency: str


class InvestmentSuggestion(BaseModel):
    id: int
    symbol: str
    name: str
    category: str
    currency: str
    expected_return_pct: Optional[float] = None
    volatility_level: Literal["low", "medium", "high"]


class InvestmentPosition(BaseModel):
    id: int
    symbol: str
    name: str
    currency: str
    quantity: float
    avg_buy_price: float
    current_price: float
    current_value: float
    pnl_abs: float
    pnl_pct: float
    # 👇 NEW
    asset_type: AssetType = "financial"


class InvestmentQuote(BaseModel):
    symbol: str
    name: str
    currency: str
    last_price: float
    change_abs: float
    change_pct: float
    last_update: Optional[datetime] = None  # 👈 nouveau champ


class InvestmentOverview(BaseModel):
    portfolio_value: float
    portfolio_currency: str
    risk_profile: Optional[InvestmentRiskProfile] = None
    capacity: Optional[InvestmentCapacity] = None
    positions: List[InvestmentPosition]
    watched_quotes: List[InvestmentQuote]
    suggestions: List[InvestmentSuggestion]


class InvestmentCreate(BaseModel):
    """
    Payload envoyé par l'app mobile pour créer un investissement
    ou un actif de patrimoine.
    """
    symbol: str = Field(..., example="VWCE")
    name: str = Field(..., example="Vanguard FTSE All-World UCITS")
    currency: str = Field("EUR", example="EUR")
    amount_invested: float = Field(..., gt=0, example=250.0)
    quantity: float = Field(..., gt=0, example=2.3)
    avg_buy_price: float = Field(..., gt=0, example=108.7)

    # 👇 NEW
    asset_type: AssetType = Field(
        default="financial",
        description="Type d'actif de patrimoine (financier, immobilier, etc.)",
    )


class InvestmentRead(BaseModel):
    """
    Représentation simple d'un investissement créé.
    Utile pour la réponse du POST.
    """
    id: int
    symbol: str
    name: str
    currency: str
    amount_invested: float
    quantity: float
    avg_buy_price: float
    created_at: datetime
    # 👇 NEW
    asset_type: AssetType = "financial"

    model_config = ConfigDict(from_attributes=True)