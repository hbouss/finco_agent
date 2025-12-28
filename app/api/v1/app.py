from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.dashboard import (
    DashboardResponse,
    DashboardUser,
    BankConnectionStatus,
    OnboardingState,
    DashboardBudgetPreview,
    DashboardEnvelopePreview,
    DashboardCoachMessage,
    BudgetHistoryItem,        # 👈 nouveau
)
from app.models.banking import BankConnection
from app.models.budget import Budget, Envelope
from app.models.notification import Notification
from app.services.analysis import analyze_budget_for_month
from app.models.user_profile import UserProfile
from app.services.bootstrap_budget import bootstrap_budget_for_user

router = APIRouter(prefix="/app", tags=["app"])


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> DashboardResponse:
    """
    Endpoint principal pour l'écran d'accueil (dashboard) de l'app mobile.
    """

    # 1) Infos user
    dash_user = DashboardUser(
        id=current_user.id,
        email=current_user.email,
        # first_name laissé à None pour l'instant (tu pourras l'ajouter plus tard)
        first_name=None,
        is_premium=current_user.is_premium,  # 👈 ajouté
    )

    # 2) Connexion bancaire (on prend la plus récente s'il y en a plusieurs)
    bank_conn: Optional[BankConnection] = (
        db.query(BankConnection)
        .filter(BankConnection.user_id == current_user.id)
        .order_by(desc(BankConnection.created_at))
        .first()
    )

    bank_status = BankConnectionStatus(
        has_connection=bool(bank_conn),
        provider=bank_conn.provider if bank_conn else None,
        last_synced_at=bank_conn.last_synced_at if bank_conn else None,
    )

    # 3) Budget courant = dernier budget (année/mois le plus récent)
    budget: Optional[Budget] = (
        db.query(Budget)
        .filter(Budget.user_id == current_user.id)
        .order_by(desc(Budget.year), desc(Budget.month))
        .first()
    )

    current_budget_preview: Optional[DashboardBudgetPreview] = None
    top_envelopes: List[DashboardEnvelopePreview] = []

    if budget:
        # Calcul d'analyse complet via ton cerveau logique
        analysis = analyze_budget_for_month(
            db=db,
            user_id=current_user.id,
            budget=budget,
        )

        current_budget_preview = DashboardBudgetPreview(
            id=budget.id,
            year=budget.year,
            month=budget.month,
            currency=budget.currency,
            total_planned=analysis.total_planned,
            total_spent=analysis.total_spent,
            total_delta=analysis.total_delta,
            status=analysis.status,
        )

        # On sélectionne quelques enveloppes "phares" pour le dashboard :
        # d'abord celles en dépassement, puis warning, puis ok
        def envelope_sort_key(e):
            # "over" > "warning" > "ok"
            order_map = {"over": 0, "warning": 1, "ok": 2}
            return order_map.get(e.status, 3), -e.spent_amount

        sorted_envs = sorted(analysis.envelopes, key=envelope_sort_key)

        # On en prend les 3 premières (ajuste si besoin)
        for env in sorted_envs[:3]:
            top_envelopes.append(
                DashboardEnvelopePreview(
                    envelope_id=env.envelope_id,
                    name=env.name,
                    category_key=env.category_key,
                    planned_amount=env.planned_amount,
                    spent_amount=env.spent_amount,
                    status=env.status,
                )
            )

    # 4) Dernier message de coach (notification type="budget_coach")
    latest_coach_message: Optional[DashboardCoachMessage] = None

    if budget is not None:
        # 🔹 On cherche d'abord une notif liée AU BUDGET COURANT
        last_coach_notif: Optional[Notification] = (
            db.query(Notification)
            .filter(
                Notification.user_id == current_user.id,
                Notification.type == "budget_coach",
                Notification.budget_id == budget.id,
            )
            .order_by(desc(Notification.created_at))
            .first()
        )
    else:
        # 🔹 Pas de budget courant → on prend la dernière notif globale (fallback)
        last_coach_notif = (
            db.query(Notification)
            .filter(
                Notification.user_id == current_user.id,
                Notification.type == "budget_coach",
            )
            .order_by(desc(Notification.created_at))
            .first()
        )

    if last_coach_notif:
        latest_coach_message = DashboardCoachMessage(
            title=last_coach_notif.title,
            body=last_coach_notif.body,
            budget_id=last_coach_notif.budget_id,
            created_at=last_coach_notif.created_at,
        )

    # 5) Onboarding (état de préparation pour l’IA)
    has_budget = budget is not None

    has_envelopes = False
    if budget:
        has_envelopes = (
                db.query(Envelope)
                .filter(
                    Envelope.user_id == current_user.id,
                    Envelope.budget_id == budget.id,
                )
                .count()
                > 0
        )

    profile = (
        db.query(UserProfile)
        .filter(UserProfile.user_id == current_user.id)
        .first()
    )

    has_profile = profile is not None

    onboarding = OnboardingState(
        has_bank_connection=bank_status.has_connection,
        has_budget=has_budget,
        has_envelopes=has_envelopes,
        has_profile=has_profile,  # 👈 ICI le champ manquant
        ready_for_ai=(
                bank_status.has_connection
                and has_budget
                and has_envelopes
                and has_profile
        ),
    )

    # 6) Nombre de notifications non lues
    unread_count = (
        db.query(Notification)
        .filter(
            Notification.user_id == current_user.id,
            Notification.read == False,  # noqa: E712
        )
        .count()
    )

    # 7) Construction de la réponse finale
    return DashboardResponse(
        user=dash_user,
        bank_connection=bank_status,
        onboarding=onboarding,
        current_budget=current_budget_preview,
        top_envelopes=top_envelopes,
        latest_coach_message=latest_coach_message,
        unread_notifications_count=unread_count,
    )


@router.post("/bootstrap-budget", response_model=DashboardResponse)
def bootstrap_budget(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> DashboardResponse:
    """
    Crée (si besoin) un budget + enveloppes starter pour l'utilisateur,
    puis renvoie le dashboard à jour.
    """

    # 1) Bootstrap du budget
    bootstrap_budget_for_user(db, user_id=current_user.id)

    # 2) Réutilisation de ta logique existante de dashboard
    return get_dashboard(db=db, current_user=current_user)


@router.get("/envelopes/current", response_model=List[DashboardEnvelopePreview])
def get_current_envelopes(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> list[DashboardEnvelopePreview]:
    """
    Renvoie toutes les enveloppes du budget le + récent de l'utilisateur.
    Utilisé par l'onglet 'Enveloppes' de l'app.
    """

    # 1) On récupère le budget courant (même logique que pour le dashboard)
    budget: Optional[Budget] = (
        db.query(Budget)
        .filter(Budget.user_id == current_user.id)
        .order_by(desc(Budget.year), desc(Budget.month))
        .first()
    )

    if not budget:
        return []

    # 2) Analyse détaillée via ton service existant
    analysis = analyze_budget_for_month(
        db=db,
        user_id=current_user.id,
        budget=budget,
    )

    # 3) On renvoie toutes les enveloppes de l'analyse
    envelopes: list[DashboardEnvelopePreview] = []
    for env in analysis.envelopes:
        envelopes.append(
            DashboardEnvelopePreview(
                envelope_id=env.envelope_id,
                name=env.name,
                category_key=env.category_key,
                planned_amount=env.planned_amount,
                spent_amount=env.spent_amount,
                status=env.status,
            )
        )

    return envelopes


@router.get("/budgets/history", response_model=List[BudgetHistoryItem])
def get_budget_history(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> list[BudgetHistoryItem]:
    """
    Historique des budgets de l'utilisateur (derniers mois).
    Utilisé par l'onglet 'Budget' côté app mobile.
    """

    # On récupère les derniers budgets de l'utilisateur (ex: 12 derniers mois)
    budgets: list[Budget] = (
        db.query(Budget)
        .filter(Budget.user_id == current_user.id)
        .order_by(desc(Budget.year), desc(Budget.month))
        .limit(12)
        .all()
    )

    items: list[BudgetHistoryItem] = []

    for budget in budgets:
        analysis = analyze_budget_for_month(
            db=db,
            user_id=current_user.id,
            budget=budget,
        )

        items.append(
            BudgetHistoryItem(
                id=budget.id,
                year=budget.year,
                month=budget.month,
                currency=budget.currency,
                total_planned=analysis.total_planned,
                total_spent=analysis.total_spent,
                total_delta=analysis.total_delta,
                status=analysis.status,
            )
        )

    return items
