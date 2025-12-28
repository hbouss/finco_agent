# app/crud/cash.py
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.banking import BankConnection, Transaction
from app.crud.banking import upsert_account, upsert_transaction

from app.models.cash import CashExpense
from app.schemas.cash import CashExpenseCreate, CashExpenseUpdate


# ----------------------------
# Helpers: Cash -> Transactions
# ----------------------------

def _get_or_create_cash_connection(db: Session, *, user_id: int) -> BankConnection:
    """
    Crée une BankConnection "manual" stable pour porter le compte Cash.
    (BankAccount.bank_connection_id est NOT NULL chez toi, donc on en a besoin.)
    """
    provider_conn_id = f"cash-{user_id}"

    conn = (
        db.query(BankConnection)
        .filter(
            BankConnection.user_id == user_id,
            BankConnection.provider == "manual",
            BankConnection.provider_connection_id == provider_conn_id,
        )
        .first()
    )
    if conn:
        return conn

    conn = BankConnection(
        user_id=user_id,
        provider="manual",
        provider_connection_id=provider_conn_id,  # unique
        status="active",
        sync_in_progress=False,
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return conn


def _get_or_create_cash_account_id(db: Session, *, user_id: int, currency: str = "EUR") -> int:
    """
    Crée / récupère un BankAccount "Cash" stable par user.
    """
    conn = _get_or_create_cash_connection(db, user_id=user_id)

    acc = upsert_account(
        db,
        user_id=user_id,
        bank_connection_id=conn.id,
        external_account_id=f"cash-{user_id}",  # stable => pas de doublon
        name="Cash",
        institution_name="Manuel",
        currency=currency or "EUR",
        current_balance=None,
        available_balance=None,
        account_type="cash",
    )
    return acc.id


def _payload_expense_date(payload: object) -> date:
    """
    Rend une date "expense_date" robuste.
    Priorités :
      1) payload.expense_date (si ton schema le supporte)
      2) payload.date (ancien champ)
      3) payload.spent_at (datetime -> date)
      4) today
    """
    if hasattr(payload, "expense_date") and getattr(payload, "expense_date") is not None:
        v = getattr(payload, "expense_date")
        if isinstance(v, date) and not isinstance(v, datetime):
            return v
        if isinstance(v, datetime):
            return v.date()

    if hasattr(payload, "date") and getattr(payload, "date") is not None:
        v = getattr(payload, "date")
        if isinstance(v, date) and not isinstance(v, datetime):
            return v
        if isinstance(v, datetime):
            return v.date()

    if hasattr(payload, "spent_at") and getattr(payload, "spent_at") is not None:
        v = getattr(payload, "spent_at")
        if isinstance(v, datetime):
            return v.date()

    return date.today()


def _cash_booking_date(exp: CashExpense) -> datetime:
    """
    Récupère la date de la dépense cash de manière robuste.
    IMPORTANT: ton modèle DB a 'expense_date' NOT NULL, donc on l'utilise en priorité.
    Fallback : date / spent_at / created_at.
    Retour: datetime timezone-aware UTC.
    """
    # ✅ NOUVEAU : expense_date (date) -> booking_date midi UTC
    if hasattr(exp, "expense_date") and getattr(exp, "expense_date") is not None:
        d = getattr(exp, "expense_date")
        if isinstance(d, date) and not isinstance(d, datetime):
            return datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=timezone.utc)
        if isinstance(d, datetime):
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

    # rétro-compat : exp.date
    if hasattr(exp, "date") and getattr(exp, "date") is not None:
        d = getattr(exp, "date")
        if isinstance(d, date) and not isinstance(d, datetime):
            return datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=timezone.utc)
        if isinstance(d, datetime):
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

    if hasattr(exp, "spent_at") and getattr(exp, "spent_at") is not None:
        dt = getattr(exp, "spent_at")
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    if hasattr(exp, "created_at") and getattr(exp, "created_at") is not None:
        dt = getattr(exp, "created_at")
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    return datetime.now(timezone.utc)


def _cash_category_key(
    db: Session,
    *,
    user_id: int,
    exp: CashExpense,
    payload: Optional[object] = None,
) -> Optional[str]:
    # 1) champs directs (payload puis exp)
    for obj in (payload, exp):
        if obj is None:
            continue
        for attr in ("category_key", "envelope_category_key"):
            if hasattr(obj, attr):
                v = getattr(obj, attr)
                if v:
                    return str(v)

    # 2) sinon: envelope_id -> Envelope.category_key
    env_id = None
    for obj in (payload, exp):
        if obj is None:
            continue
        if hasattr(obj, "envelope_id") and getattr(obj, "envelope_id"):
            env_id = int(getattr(obj, "envelope_id"))
            break

    if not env_id:
        return None

    from app.models.budget import Envelope  # import local pour éviter circular import

    env = (
        db.query(Envelope)
        .filter(Envelope.id == env_id, Envelope.user_id == user_id)
        .first()
    )
    if not env or not getattr(env, "category_key", None):
        return None

    return str(env.category_key)


def _upsert_cash_expense_as_transaction(
    db: Session,
    *,
    user_id: int,
    exp: CashExpense,
    payload: Optional[object] = None,
) -> Transaction:
    """
    Crée/MAJ la ligne dans transactions qui représente la dépense cash.
    external_transaction_id est stable => "cash-{cashExpenseId}".
    """
    amount = float(getattr(exp, "amount", 0) or 0)
    amount = -abs(amount)  # dépense

    currency = getattr(exp, "currency", None) or "EUR"
    description = getattr(exp, "description", None) or getattr(exp, "label", None) or "Dépense cash"

    category_key = _cash_category_key(db, user_id=user_id, exp=exp, payload=payload)
    if not category_key:
        # ✅ On force l'affectation à une enveloppe : sinon pas de déduction enveloppe/budget
        raise ValueError("Cash expense must be assigned to an envelope (missing category_key/envelope_id).")

    account_id = _get_or_create_cash_account_id(db, user_id=user_id, currency=currency)
    booking_date = _cash_booking_date(exp)

    tx = upsert_transaction(
        db,
        user_id=user_id,
        account_id=account_id,
        external_transaction_id=f"cash-{exp.id}",
        amount=amount,
        currency=str(currency),
        description=str(description) if description else None,
        raw_category="cash",
        booking_date=booking_date,
        value_date=None,
        is_pending=False,   # booked direct
        is_deleted=False,
        category=str(category_key),  # clé enveloppe
    )
    return tx


def _mark_cash_transaction_deleted(db: Session, *, user_id: int, cash_expense_id: int) -> None:
    tx = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.external_transaction_id == f"cash-{cash_expense_id}",
        )
        .first()
    )
    if not tx:
        return
    tx.is_deleted = True
    tx.is_pending = False
    db.add(tx)
    db.commit()


# ----------------------------
# Public CRUD API used by v1/cash.py
# ----------------------------

def get_cash_expenses_for_day(db: Session, *, user_id: int, day: date) -> List[CashExpense]:
    q = db.query(CashExpense).filter(CashExpense.user_id == user_id)

    # ✅ prioritaire : expense_date (ton cas)
    if hasattr(CashExpense, "expense_date"):
        q = q.filter(CashExpense.expense_date == day)

    # rétro-compat : date
    elif hasattr(CashExpense, "date"):
        q = q.filter(CashExpense.date == day)

    elif hasattr(CashExpense, "spent_at"):
        start = datetime(day.year, day.month, day.day, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=timezone.utc)
        q = q.filter(CashExpense.spent_at >= start, CashExpense.spent_at <= end)

    return q.order_by(getattr(CashExpense, "id").desc()).all()


def list_cash_expenses(
    db: Session,
    *,
    user_id: int,
    day: Optional[date] = None,
    month: Optional[int] = None,
    year: Optional[int] = None,
) -> List[CashExpense]:
    q = db.query(CashExpense).filter(CashExpense.user_id == user_id)

    if day is not None:
        if hasattr(CashExpense, "expense_date"):
            q = q.filter(CashExpense.expense_date == day)
        elif hasattr(CashExpense, "date"):
            q = q.filter(CashExpense.date == day)
        elif hasattr(CashExpense, "spent_at"):
            start = datetime(day.year, day.month, day.day, 0, 0, 0, tzinfo=timezone.utc)
            end = datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=timezone.utc)
            q = q.filter(CashExpense.spent_at >= start, CashExpense.spent_at <= end)

    elif month is not None:
        if year is None:
            year = datetime.now(timezone.utc).year

        start = datetime(year, month, 1, 0, 0, 0, tzinfo=timezone.utc)
        if month == 12:
            end = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        else:
            end = datetime(year, month + 1, 1, 0, 0, 0, tzinfo=timezone.utc)

        if hasattr(CashExpense, "expense_date"):
            q = q.filter(CashExpense.expense_date >= start.date(), CashExpense.expense_date < end.date())
        elif hasattr(CashExpense, "date"):
            q = q.filter(CashExpense.date >= start.date(), CashExpense.date < end.date())
        elif hasattr(CashExpense, "spent_at"):
            q = q.filter(CashExpense.spent_at >= start, CashExpense.spent_at < end)

    else:
        today = date.today()
        return get_cash_expenses_for_day(db, user_id=user_id, day=today)

    return q.order_by(getattr(CashExpense, "id").desc()).all()


def get_cash_expense_by_id(db: Session, *, user_id: int, expense_id: int) -> Optional[CashExpense]:
    return (
        db.query(CashExpense)
        .filter(CashExpense.user_id == user_id, CashExpense.id == expense_id)
        .first()
    )


def create_cash_expense(db: Session, *, user_id: int, payload: CashExpenseCreate) -> CashExpense:
    """
    1) crée la dépense cash (table cash_expenses)
    2) miroir dans transactions (table transactions) => déduction enveloppe + budget
    """
    exp = CashExpense(user_id=user_id)

    # ✅ IMPORTANT: ta DB impose expense_date NOT NULL
    if hasattr(exp, "expense_date"):
        exp.expense_date = _payload_expense_date(payload)

    # champs attendus
    if hasattr(payload, "amount"):
        exp.amount = float(payload.amount)
    if hasattr(payload, "currency") and getattr(payload, "currency") is not None and hasattr(exp, "currency"):
        exp.currency = getattr(payload, "currency")
    if hasattr(payload, "description") and hasattr(exp, "description"):
        exp.description = getattr(payload, "description")

    # rétro-compat date/spent_at (si ton modèle les a encore)
    if hasattr(payload, "date") and getattr(payload, "date") is not None and hasattr(exp, "date"):
        exp.date = getattr(payload, "date")
    if hasattr(payload, "spent_at") and getattr(payload, "spent_at") is not None and hasattr(exp, "spent_at"):
        exp.spent_at = getattr(payload, "spent_at")

    # category_key / envelope_category_key / envelope_id
    for attr in ("category_key", "envelope_category_key", "envelope_id"):
        if hasattr(payload, attr) and getattr(payload, attr) is not None and hasattr(exp, attr):
            setattr(exp, attr, getattr(payload, attr))

    db.add(exp)
    db.commit()
    db.refresh(exp)

    # ✅ miroir => transactions (et donc visible dans détail enveloppe)
    _upsert_cash_expense_as_transaction(db, user_id=user_id, exp=exp, payload=payload)
    return exp


def update_cash_expense(db: Session, exp: CashExpense, payload: CashExpenseUpdate) -> CashExpense:
    """
    MAJ cash + MAJ transaction miroir
    """
    if hasattr(payload, "amount") and getattr(payload, "amount") is not None:
        exp.amount = float(getattr(payload, "amount"))

    if hasattr(payload, "currency") and getattr(payload, "currency") is not None and hasattr(exp, "currency"):
        exp.currency = getattr(payload, "currency")

    if hasattr(payload, "description") and getattr(payload, "description") is not None and hasattr(exp, "description"):
        exp.description = getattr(payload, "description")

    # ✅ si update payload contient expense_date/date => on met à jour expense_date
    if hasattr(payload, "expense_date") and getattr(payload, "expense_date") is not None and hasattr(exp, "expense_date"):
        exp.expense_date = getattr(payload, "expense_date")
    elif hasattr(payload, "date") and getattr(payload, "date") is not None and hasattr(exp, "expense_date"):
        exp.expense_date = getattr(payload, "date")

    # rétro-compat
    if hasattr(payload, "date") and getattr(payload, "date") is not None and hasattr(exp, "date"):
        exp.date = getattr(payload, "date")

    if hasattr(payload, "spent_at") and getattr(payload, "spent_at") is not None and hasattr(exp, "spent_at"):
        exp.spent_at = getattr(payload, "spent_at")

    for attr in ("category_key", "envelope_category_key", "envelope_id"):
        if hasattr(payload, attr) and getattr(payload, attr) is not None and hasattr(exp, attr):
            setattr(exp, attr, getattr(payload, attr))

    db.add(exp)
    db.commit()
    db.refresh(exp)

    _upsert_cash_expense_as_transaction(db, user_id=exp.user_id, exp=exp, payload=payload)
    return exp


def delete_cash_expense(db: Session, exp: CashExpense) -> None:
    """
    1) marque la transaction miroir comme supprimée
    2) supprime la dépense cash (ou soft-delete si ton modèle le supporte)
    """
    _mark_cash_transaction_deleted(db, user_id=exp.user_id, cash_expense_id=exp.id)

    # soft delete si dispo
    if hasattr(exp, "is_deleted"):
        exp.is_deleted = True
        db.add(exp)
        db.commit()
        return

    db.delete(exp)
    db.commit()