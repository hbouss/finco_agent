from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.budget import (
    BudgetCreate,
    BudgetUpdate,
    BudgetRead,
    BudgetWithEnvelopes,
    EnvelopeCreate,
    EnvelopeUpdate,
    EnvelopeRead,
)
from app.crud.budget import (
    list_budgets_for_user,
    get_budget_by_id,
    create_budget,
    update_budget,
    list_envelopes_for_budget,
    create_envelope,
    get_envelope_by_id,
    update_envelope,
)
from app.schemas.analysis import BudgetAnalysis
from app.schemas.coach import CoachResponse
from app.services.analysis import analyze_budget_for_month
from app.services.coach import generate_coach_message

router = APIRouter(prefix="/budget", tags=["budget"])


@router.get("/budgets", response_model=List[BudgetRead])
def list_budgets(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    budgets = list_budgets_for_user(db, user_id=current_user.id)
    return budgets


@router.post("/budgets", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def create_new_budget(
    budget_in: BudgetCreate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    budget = create_budget(db, user_id=current_user.id, budget_in=budget_in)
    return budget


@router.get("/budgets/{budget_id}", response_model=BudgetWithEnvelopes)
def get_budget_detail(
    budget_id: int,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    budget = get_budget_by_id(db, user_id=current_user.id, budget_id=budget_id)
    if not budget:
        raise HTTPException(status_code=404, detail="Budget introuvable.")

    envelopes = list_envelopes_for_budget(
        db,
        user_id=current_user.id,
        budget_id=budget_id,
    )

    return BudgetWithEnvelopes(
        id=budget.id,
        year=budget.year,
        month=budget.month,
        currency=budget.currency,
        planned_income=budget.planned_income,
        envelopes=envelopes,
    )

@router.get("/budgets/{budget_id}/analysis", response_model=BudgetAnalysis)
def analyze_budget_endpoint(
    budget_id: int,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    from app.crud.budget import get_budget_by_id  # import local pour éviter cycles éventuels

    budget = get_budget_by_id(db, user_id=current_user.id, budget_id=budget_id)
    if not budget:
        raise HTTPException(status_code=404, detail="Budget introuvable.")

    analysis = analyze_budget_for_month(
        db,
        user_id=current_user.id,
        budget=budget,
    )
    return analysis



@router.get("/budgets/{budget_id}/coach", response_model=CoachResponse)
def get_budget_coach_message(
    budget_id: int,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    budget = get_budget_by_id(db, user_id=current_user.id, budget_id=budget_id)
    if not budget:
        raise HTTPException(status_code=404, detail="Budget introuvable.")

    # 1) Analyse chiffrée
    analysis = analyze_budget_for_month(
        db,
        user_id=current_user.id,
        budget=budget,
    )

    # 2) Message IA
    coach_message = generate_coach_message(analysis)

    return CoachResponse(
        analysis=analysis,
        coach_message=coach_message,
    )


@router.patch("/budgets/{budget_id}", response_model=BudgetRead)
def update_budget_endpoint(
    budget_id: int,
    budget_in: BudgetUpdate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    budget = get_budget_by_id(db, user_id=current_user.id, budget_id=budget_id)
    if not budget:
        raise HTTPException(status_code=404, detail="Budget introuvable.")

    budget = update_budget(db, budget, budget_in)
    return budget


@router.get("/budgets/{budget_id}/envelopes", response_model=List[EnvelopeRead])
def list_envelopes(
    budget_id: int,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    """
    Renvoie les enveloppes DU BUDGET demandé,
    en fusionnant les doublons pour la catégorie 'other_unknown'
    (autres dépenses hors enveloppe).
    """
    raw_envelopes = list_envelopes_for_budget(
        db,
        user_id=current_user.id,
        budget_id=budget_id,
    )

    merged: List[EnvelopeRead] = []

    # on garde une seule enveloppe "other_unknown"
    other_env: Optional[EnvelopeRead] = None

    for env in raw_envelopes:
        # ⚠️ adapte la clé si ton "autres dépenses hors enveloppes"
        # utilise un autre category_key
        if env.category_key == "other_unknown":
            if other_env is None:
                # première fois -> on la garde telle quelle
                other_env = EnvelopeRead(
                    id=env.id,
                    budget_id=env.budget_id,
                    user_id=env.user_id,
                    name=env.name,
                    category_key=env.category_key,
                    planned_amount=env.planned_amount,
                    spent_amount=env.spent_amount,
                    # ajoute ici les champs éventuels de EnvelopeRead
                )
                merged.append(other_env)
            else:
                # doublon -> on cumule
                other_env.planned_amount += env.planned_amount
                other_env.spent_amount += env.spent_amount
        else:
            merged.append(env)

    return merged


@router.post(
    "/budgets/{budget_id}/envelopes",
    response_model=EnvelopeRead,
    status_code=status.HTTP_201_CREATED,
)
def create_new_envelope(
    budget_id: int,
    envelope_in: EnvelopeCreate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    budget = get_budget_by_id(db, user_id=current_user.id, budget_id=budget_id)
    if not budget:
        raise HTTPException(status_code=404, detail="Budget introuvable.")

    envelope = create_envelope(
        db,
        user_id=current_user.id,
        budget_id=budget_id,
        envelope_in=envelope_in,
    )
    return envelope


@router.patch("/envelopes/{envelope_id}", response_model=EnvelopeRead)
def update_envelope_endpoint(
    envelope_id: int,
    envelope_in: EnvelopeUpdate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    envelope = get_envelope_by_id(
        db,
        user_id=current_user.id,
        envelope_id=envelope_id,
    )
    if not envelope:
        raise HTTPException(status_code=404, detail="Enveloppe introuvable.")

    envelope = update_envelope(db, envelope, envelope_in)
    return envelope