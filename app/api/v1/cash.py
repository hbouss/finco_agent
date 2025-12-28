# app/api/v1/cash.py
from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.cash import (
    DailyCashCheckStatus,
    CashExpenseCreate,
    CashExpenseRead, CashExpenseUpdate,
)
from app.crud.cash import (
    get_cash_expenses_for_day,
    create_cash_expense,
    list_cash_expenses,
    get_cash_expense_by_id,  # 👈
    update_cash_expense,  # 👈
    delete_cash_expense,
    # ✅ NEW
)

router = APIRouter(prefix="/cash", tags=["cash"])


@router.get("/check-today", response_model=DailyCashCheckStatus)
def check_today_cash(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> DailyCashCheckStatus:
    """
    Endpoint appelé par l'app (par ex. à l'ouverture) pour savoir
    si on pose la question “Tu as utilisé du cash aujourd'hui ?”.
    """
    today = date.today()
    expenses = get_cash_expenses_for_day(
        db, user_id=current_user.id, day=today
    )

    total = sum(e.amount for e in expenses)

    # logique simple pour commencer :
    already_answered = len(expenses) > 0
    should_ask = not already_answered  # plus tard : logique plus fine

    question = (
        "Tu as utilisé du cash aujourd’hui ? "
        "Si oui, combien et pour quoi ?"
    )

    return DailyCashCheckStatus(
        date=today,
        should_ask=should_ask,
        already_answered=already_answered,
        question=question,
        total_cash_today=total,
        expenses=[
            CashExpenseRead.model_validate(e) for e in expenses
        ],
    )


# app/api/v1/cash.py

@router.post("/expenses", response_model=CashExpenseRead)
def add_cash_expense(
    payload: CashExpenseCreate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> CashExpenseRead:

    envelope_id = getattr(payload, "envelope_id", None)
    category_key = getattr(payload, "category_key", None) or getattr(payload, "envelope_category_key", None)

    if not envelope_id and not category_key:
        raise HTTPException(
            status_code=422,
            detail="Une dépense cash doit être affectée à une enveloppe (envelope_id ou category_key).",
        )

    expense = create_cash_expense(db, user_id=current_user.id, payload=payload)
    return CashExpenseRead.model_validate(expense)

@router.get("/expenses", response_model=List[CashExpenseRead])
def list_cash_expenses_endpoint(
    date_param: Optional[date] = Query(None, alias="date"),
    month: Optional[int] = Query(None, ge=1, le=12),
    year: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> list[CashExpenseRead]:
    """
    Historique des dépenses cash :
    - GET /cash/expenses?date=YYYY-MM-DD → ce jour-là
    - GET /cash/expenses?month=11&year=2025 → tout le mois
    - GET /cash/expenses → par défaut : aujourd’hui
    """
    expenses = list_cash_expenses(
        db,
        user_id=current_user.id,
        day=date_param,
        month=month,
        year=year,
    )
    return [CashExpenseRead.model_validate(e) for e in expenses]


@router.patch("/expenses/{expense_id}", response_model=CashExpenseRead)
def edit_cash_expense(
    expense_id: int,
    payload: CashExpenseUpdate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> CashExpenseRead:
    expense = get_cash_expense_by_id(
        db,
        user_id=current_user.id,
        expense_id=expense_id,
    )
    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Dépense cash introuvable.",
        )

    expense = update_cash_expense(db, expense, payload)
    return CashExpenseRead.model_validate(expense)


@router.delete("/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cash_expense_endpoint(
    expense_id: int,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
) -> None:
    expense = get_cash_expense_by_id(
        db,
        user_id=current_user.id,
        expense_id=expense_id,
    )
    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Dépense cash introuvable.",
        )

    delete_cash_expense(db, expense)
    return None