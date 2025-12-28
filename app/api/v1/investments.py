# app/api/v1/investments.py

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.schemas.investments import (
    InvestmentOverview,
    InvestmentCreate,
    InvestmentRead,
)
from app.schemas.user import UserRead
from app.services.investments import (
    build_investment_overview_for_user,
    create_investment_for_user,
)

from app.db.session import get_db
from app.dependencies.auth import require_premium_user
from app.models.user import User

router = APIRouter(
    prefix="/investments",
    tags=["investments"],
)


@router.get("/overview", response_model=InvestmentOverview)
async def get_investment_overview(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(require_premium_user),  # 👈 premium only
) -> InvestmentOverview:
    return await build_investment_overview_for_user(current_user.id, db)


@router.post(
    "",
    response_model=InvestmentRead,
    status_code=201,
)
async def create_investment(
    payload: InvestmentCreate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(require_premium_user),  # 👈 premium only
) -> InvestmentRead:
    # on essaye de lire un éventuel flag is_premium sur le user
    is_premium = getattr(current_user, "is_premium", None)

    return await create_investment_for_user(
        user_id=current_user.id,
        db=db,
        payload=payload,
        is_premium=is_premium,
    )