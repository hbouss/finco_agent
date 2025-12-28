# app/api/v1/envelopes.py
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.banking import TransactionRead
from app.models.banking import Transaction

# ⚠️ adapte l'import selon ton modèle Envelope réel
from app.models.budget import Envelope

router = APIRouter(prefix="/envelopes", tags=["envelopes"])


@router.get("/{envelope_id}/transactions", response_model=List[TransactionRead])
def list_envelope_transactions(
    envelope_id: int,
    only_booked: bool = Query(True, alias="only_booked"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> List[TransactionRead]:
    """
    Historique des dépenses affectées à l'enveloppe.

    Règle :
      - tx.category == envelope.category_key
      - dépenses uniquement : tx.amount < 0
      - only_booked=true => exclut pending + deleted

    ✅ Inclut CB/virement + cash, car cash est aussi dans la table transactions.
    """

    env = (
        db.query(Envelope)
        .filter(Envelope.id == envelope_id, Envelope.user_id == current_user.id)
        .first()
    )
    if not env:
        raise HTTPException(status_code=404, detail="Envelope not found")

    if not getattr(env, "category_key", None):
        raise HTTPException(status_code=400, detail="Envelope has no category_key")

    q = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == current_user.id,
            Transaction.category == str(env.category_key),
            Transaction.amount < 0,
            Transaction.is_deleted == False,  # noqa: E712
        )
        .order_by(Transaction.booking_date.desc(), Transaction.id.desc())
    )

    if only_booked:
        q = q.filter(Transaction.is_pending == False)  # noqa: E712

    txs = q.offset(offset).limit(limit).all()
    return [TransactionRead.model_validate(t) for t in txs]