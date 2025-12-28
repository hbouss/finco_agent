from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.banking import TransactionCreate, TransactionRead
from app.models.banking import BankAccount, BankConnection, Transaction

router = APIRouter(prefix="/debug", tags=["debug"])


def _get_or_create_default_account(db: Session, user_id: int) -> BankAccount:
    account = (
        db.query(BankAccount)
        .filter(
            BankAccount.user_id == user_id,
            BankAccount.is_active == True,  # noqa: E712
        )
        .first()
    )
    if account:
        return account

    demo_conn = _get_or_create_demo_connection(db, user_id=user_id)

    # ⚠️ external_account_id est NOT NULL dans ton modèle → on lui met une valeur de démo
    account = BankAccount(
        user_id=user_id,
        bank_connection_id=demo_conn.id,
        external_account_id=f"demo-account-{user_id}",  # ✅ valeur NON nulle
        name="Compte principal (démo)",
        institution_name="Demo Bank",
        iban_masked=None,
        currency="EUR",
        account_type="checking",
        current_balance=0.0,
        available_balance=0.0,
        is_active=True,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


@router.post(
    "/transactions",
    response_model=List[TransactionRead],
    summary="Créer des transactions de test (démo uniquement)",
)
def create_fake_transactions(
    transactions_in: List[TransactionCreate],
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    default_account = _get_or_create_default_account(db, user_id=current_user.id)

    created: list[Transaction] = []

    for idx, tx_in in enumerate(transactions_in):
        account_id = tx_in.account_id or default_account.id
        booking_date = tx_in.booking_date or datetime.now(timezone.utc)

        # 🔑 si pas d'external_transaction_id fourni, on génère un id de démo
        external_id = tx_in.external_transaction_id or (
            f"demo-tx-{current_user.id}-{idx}-{int(booking_date.timestamp())}"
        )

        tx = Transaction(
            user_id=current_user.id,
            account_id=account_id,
            external_transaction_id=external_id,  # ✅ important
            amount=tx_in.amount,
            currency=tx_in.currency or default_account.currency,
            description=tx_in.description,
            raw_category=tx_in.raw_category or tx_in.category,
            category=tx_in.category,
            booking_date=booking_date,
            value_date=tx_in.value_date,
            is_pending=False,
            is_deleted=False,
        )
        db.add(tx)
        created.append(tx)

    db.commit()

    for tx in created:
        db.refresh(tx)

    return created


def _get_or_create_demo_connection(db: Session, user_id: int) -> BankConnection:
    conn = (
        db.query(BankConnection)
        .filter(
            BankConnection.user_id == user_id,
            BankConnection.provider == "demo",
        )
        .first()
    )
    if conn:
        return conn

    conn = BankConnection(
        user_id=user_id,
        provider="demo",
        provider_connection_id=f"demo-{user_id}",  # NOT NULL dans ton modèle
        status="connected",
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return conn