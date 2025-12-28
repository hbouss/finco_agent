import re
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.budget import Budget, Envelope
from app.schemas.budget import BudgetCreate, BudgetUpdate, EnvelopeCreate, EnvelopeUpdate


# --- BUDGETS ---


def list_budgets_for_user(db: Session, user_id: int) -> List[Budget]:
    return (
        db.query(Budget)
        .filter(Budget.user_id == user_id)
        .order_by(Budget.year.desc(), Budget.month.desc())
        .all()
    )


def get_budget_by_id(db: Session, user_id: int, budget_id: int) -> Optional[Budget]:
    return (
        db.query(Budget)
        .filter(Budget.id == budget_id, Budget.user_id == user_id)
        .first()
    )


def create_budget(db: Session, user_id: int, budget_in: BudgetCreate) -> Budget:
    budget = Budget(
        user_id=user_id,
        year=budget_in.year,
        month=budget_in.month,
        currency=budget_in.currency,
        planned_income=budget_in.planned_income,
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return budget


def update_budget(
    db: Session,
    budget: Budget,
    budget_in: BudgetUpdate,
) -> Budget:
    if budget_in.planned_income is not None:
        budget.planned_income = budget_in.planned_income
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return budget


# --- ENVELOPES ---


def list_envelopes_for_budget(
    db: Session,
    user_id: int,
    budget_id: int,
) -> List[Envelope]:
    return (
        db.query(Envelope)
        .filter(
            Envelope.user_id == user_id,
            Envelope.budget_id == budget_id,
        )
        .order_by(Envelope.id.asc())
        .all()
    )

def _slugify_category_key(name: str) -> str:
    """
    Transforme un nom libre ("Animaux de compagnie") en clé propre :
      -> "animaux_de_compagnie"
    """
    s = name.lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s)
    return s.strip("_") or "custom_envelope"


def create_envelope(
    db: Session,
    user_id: int,
    budget_id: int,
    envelope_in: EnvelopeCreate,
) -> Envelope:
    category_key = envelope_in.category_key or _slugify_category_key(envelope_in.name)

    envelope = Envelope(
        user_id=user_id,
        budget_id=budget_id,
        name=envelope_in.name,
        category_key=category_key,
        planned_amount=envelope_in.planned_amount,
        spent_amount=0,
        note=envelope_in.note,
    )
    db.add(envelope)
    db.commit()
    db.refresh(envelope)
    return envelope

def create_envelope(
    db: Session,
    user_id: int,
    budget_id: int,
    envelope_in: EnvelopeCreate,
) -> Envelope:
    # ✅ si l'utilisateur ne fournit pas category_key,
    # on la génère automatiquement depuis le name
    category_key = envelope_in.category_key or _slugify_category_key(
        envelope_in.name
    )
    envelope = Envelope(
        user_id=user_id,
        budget_id=budget_id,
        name=envelope_in.name,
        category_key=category_key,
        planned_amount=envelope_in.planned_amount,
        spent_amount=0,
        note=envelope_in.note,
    )
    db.add(envelope)
    db.commit()
    db.refresh(envelope)
    return envelope


def get_envelope_by_id(
    db: Session,
    user_id: int,
    envelope_id: int,
) -> Optional[Envelope]:
    return (
        db.query(Envelope)
        .filter(
            Envelope.id == envelope_id,
            Envelope.user_id == user_id,
        )
        .first()
    )


def update_envelope(
    db: Session,
    envelope: Envelope,
    envelope_in: EnvelopeUpdate,
) -> Envelope:
    if envelope_in.name is not None:
        envelope.name = envelope_in.name
    if envelope_in.planned_amount is not None:
        envelope.planned_amount = envelope_in.planned_amount
    if envelope_in.note is not None:
        envelope.note = envelope_in.note

    db.add(envelope)
    db.commit()
    db.refresh(envelope)
    return envelope