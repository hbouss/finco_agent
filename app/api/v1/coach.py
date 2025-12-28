# app/api/v1/coach.py
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc
from datetime import datetime, timezone
from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.coach import (
    CoachConversation,
    CoachMessageCreate,
    CoachMessageRead,
)
from app.crud.coach import get_last_messages_for_user, create_message
from app.services.coach import generate_coach_reply
from app.services.analysis import analyze_budget_for_month
from app.models.budget import Budget
from app.models.user_profile import UserProfile

router = APIRouter(prefix="/coach", tags=["coach"])


@router.get("/messages", response_model=CoachConversation)
def get_my_conversation(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> CoachConversation:
    msgs = get_last_messages_for_user(db, user_id=current_user.id, limit=limit)
    # on renvoie dans l’ordre chronologique ascendant côté client
    msgs_sorted = list(reversed(msgs))
    return CoachConversation(messages=msgs_sorted)


@router.post("/messages", response_model=CoachConversation)
def send_message_to_coach(
    payload: CoachMessageCreate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> CoachConversation:
    # 1) Enregistrer le message utilisateur
    create_message(
        db,
        user_id=current_user.id,
        role="user",
        content=payload.content,
        type="user_chat",
    )

    # 2.1 🔎 Sélection du DERNIER budget réel (pas futur)
    now = datetime.now(timezone.utc)
    current_year = now.year
    current_month = now.month

    budget = (
        db.query(Budget)
        .filter(
            Budget.user_id == current_user.id,
            # on évite les budgets dans le futur
            (Budget.year < current_year)
            | ((Budget.year == current_year) & (Budget.month <= current_month)),
        )
        .order_by(desc(Budget.year), desc(Budget.month), desc(Budget.id))
        .first()
    )

    analysis = None
    if budget:
        analysis = analyze_budget_for_month(
            db=db,
            user_id=current_user.id,
            budget=budget,
        )

    # 2.2 Profil financier
    profile = (
        db.query(UserProfile)
        .filter(UserProfile.user_id == current_user.id)
        .first()
    )

    # 2.3 Historique de conversation
    msgs = get_last_messages_for_user(
        db,
        user_id=current_user.id,
        limit=10,
    )
    msgs_for_history = list(reversed(msgs))

    history = [
        {"role": m.role, "content": m.content}
        for m in msgs_for_history
    ]

    # 3) Réponse du coach IA
    reply_text = generate_coach_reply(
        user_message=payload.content,
        analysis=analysis,
        profile=profile,
        history=history,
    )

    # 4) Sauvegarder la réponse du coach
    create_message(
        db,
        user_id=current_user.id,
        role="coach",
        content=reply_text,
        type="coach_reply",
    )

    # 5) Renvoyer la conversation complète
    all_msgs = get_last_messages_for_user(db, user_id=current_user.id, limit=50)
    all_msgs_sorted = list(reversed(all_msgs))
    return CoachConversation(messages=all_msgs_sorted)