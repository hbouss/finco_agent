# app/api/v1/account.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Literal

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.crud.user import get_user_by_id
from app.core.security import verify_password, get_password_hash

router = APIRouter(prefix="/account", tags=["account"])


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class ChangePlanRequest(BaseModel):
    # plus tard tu pourras gérer plusieurs plans
    plan: Literal["free", "premium"]


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    user = get_user_by_id(db, current_user.id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Utilisateur introuvable",
        )

    # Vérifier l'ancien mot de passe
    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mot de passe actuel incorrect.",
        )

    # Mettre à jour le mot de passe
    user.hashed_password = get_password_hash(payload.new_password)
    db.commit()

    return {"detail": "Mot de passe mis à jour."}


@router.post("/change-plan")
def change_plan(
    payload: ChangePlanRequest,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    user = get_user_by_id(db, current_user.id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Utilisateur introuvable",
        )

    # ⚠️ TEMPORAIRE : on bascule juste le flag is_premium
    # Plus tard, tu brancheras Stripe / paiement ici
    user.is_premium = payload.plan == "premium"
    db.commit()
    db.refresh(user)

    return {"detail": "Plan mis à jour.", "is_premium": user.is_premium}