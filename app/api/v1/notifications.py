from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.notification import NotificationRead
from app.crud.notification import (
    list_notifications_for_user,
    mark_notification_as_read,
)
from app.models.notification import Notification

# ✅ nouveaux imports pour le debug budget/coach
from app.models.budget import Budget
from app.services.analysis import analyze_budget_for_month   # <-- ICI (analysis, pas budget_analysis)
from app.services.coach import generate_coach_message

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/", response_model=List[NotificationRead])
def list_my_notifications(
    unread_only: bool = False,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    notifs = list_notifications_for_user(
        db,
        user_id=current_user.id,
        unread_only=unread_only,
    )
    return notifs


@router.post("/{notification_id}/read", response_model=NotificationRead)
def mark_as_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    notif = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
        )
        .first()
    )

    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification introuvable.")

    notif = mark_notification_as_read(db, notification=notif)
    return notif

@router.post(
    "/debug/budget/{budget_id}/coach",
    response_model=NotificationRead,
    summary="(DEBUG) Générer une notification coach pour un budget donné",
)
def debug_create_coach_notification_for_budget(
    budget_id: int,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    """
    Endpoint de debug : force la génération d'une notification 'budget_coach'
    pour un budget précis de l'utilisateur courant.
    """

    # 1. Vérifier que le budget appartient au user connecté
    budget = (
        db.query(Budget)
        .filter(
            Budget.id == budget_id,
            Budget.user_id == current_user.id,
        )
        .first()
    )
    if not budget:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Budget introuvable pour cet utilisateur.",
        )

    # 2. Calculer l'analyse du budget (dépenses par enveloppe, dépassements, etc.)
    analysis = analyze_budget_for_month(
        db=db,
        user_id=current_user.id,
        budget=budget,
    )

    # 3. Générer le message de coach via l'IA
    coach_text = generate_coach_message(analysis)  # 👈 c'est un str
    if not coach_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Impossible de générer un message coach.",
        )

    # 4. Créer la notification en base
    notif = Notification(
        user_id=current_user.id,
        type="budget_coach",
        title="Coach budget du mois",  # 👈 titre fixe pour le moment
        body=coach_text,               # 👈 on stocke le texte IA ici
        budget_id=budget.id,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)

    return notif
