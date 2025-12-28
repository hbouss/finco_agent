from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Literal

from pydantic import BaseModel, EmailStr


class DashboardUser(BaseModel):
    """Infos basiques de l'utilisateur pour l'écran d'accueil."""
    id: int
    email: EmailStr
    first_name: Optional[str] = None  # au cas où tu l'ajoutes plus tard
    is_premium: bool = False  # 👈 NEW


class DashboardBudgetPreview(BaseModel):
    """
    Résumé du budget courant (ou sélectionné) pour l'affichage rapide
    sur le dashboard.
    """
    id: int
    year: int
    month: int
    currency: str

    total_planned: float
    total_spent: float
    total_delta: float
    status: str  # "ok" | "warning" | "over"


class DashboardEnvelopePreview(BaseModel):
    """
    Enveloppes "top" à afficher sur le dashboard (ex : celles qui sont en dépassement
    ou les plus importantes).
    """
    envelope_id: int
    name: str
    category_key: Optional[str] = None

    planned_amount: float
    spent_amount: float
    status: str   # "ok" | "warning" | "over"


class DashboardCoachMessage(BaseModel):
    """
    Dernier message de coach généré par l’agent IA
    (lié à un budget donné).
    """
    title: str
    body: str
    budget_id: Optional[int] = None
    created_at: Optional[datetime] = None


class BankConnectionStatus(BaseModel):
    """
    État de la connexion bancaire.
    Très important pour l’onboarding : tant que ce n’est pas connecté,
    l’agent IA ne pourra pas personnaliser les conseils.
    """
    has_connection: bool
    provider: Optional[str] = None        # ex: "linxo", "budget_insight", "demo"
    last_synced_at: Optional[datetime] = None


class OnboardingState(BaseModel):
    """
    Résumé de l'état d’onboarding pour le mobile :
    - compte bancaire connecté ?
    - budget créé ?
    - enveloppes configurées ?
    - prêt pour l’IA ?
    """
    has_bank_connection: bool
    has_budget: bool
    has_envelopes: bool
    ready_for_ai: bool
    has_profile: bool  # 👈 NEW


class DashboardResponse(BaseModel):
    """
    Schéma de réponse complet pour l’endpoint /app/dashboard
    que l’app Expo consommera.
    """
    user: DashboardUser
    bank_connection: BankConnectionStatus
    onboarding: OnboardingState

    current_budget: Optional[DashboardBudgetPreview] = None
    top_envelopes: List[DashboardEnvelopePreview] = []
    latest_coach_message: Optional[DashboardCoachMessage] = None

    unread_notifications_count: int

class BudgetHistoryItem(BaseModel):
    id: int
    year: int
    month: int
    currency: str

    total_planned: float
    total_spent: float
    total_delta: float
    status: Literal["ok", "warning", "over"]