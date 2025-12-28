# app/crud/banking.py
from typing import List, Optional
from datetime import datetime, timezone, timedelta

from sqlalchemy import func, and_, or_
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.banking import BankAccount, Transaction, BankConnection


# ------------------------
# Connexions bancaires
# ------------------------

def get_user_connections(db: Session, user_id: int) -> List[BankConnection]:
    return (
        db.query(BankConnection)
        .filter(BankConnection.user_id == user_id)
        .order_by(BankConnection.created_at.desc())
        .all()
    )


def get_latest_connection(db: Session, user_id: int) -> Optional[BankConnection]:
    return (
        db.query(BankConnection)
        .filter(BankConnection.user_id == user_id)
        .order_by(BankConnection.created_at.desc())
        .first()
    )


def get_latest_provider_connection(db: Session, *, user_id: int, provider: str) -> Optional[BankConnection]:
    return (
        db.query(BankConnection)
        .filter(
            BankConnection.user_id == user_id,
            BankConnection.provider == provider,
        )
        .order_by(BankConnection.created_at.desc())
        .first()
    )


def get_best_tink_connection(db: Session, *, user_id: int) -> Optional[BankConnection]:
    """
    ✅ Connexion Tink "avec données":
    - active
    - a au moins 1 compte rattaché
    - priorité à celle sync la plus récente
    """
    q = (
        db.query(BankConnection)
        .join(BankAccount, BankAccount.bank_connection_id == BankConnection.id)
        .filter(
            BankConnection.user_id == user_id,
            BankConnection.provider == "tink",
            BankConnection.status == "active",
        )
        .group_by(BankConnection.id)
        .order_by(
            func.coalesce(BankConnection.last_synced_at, BankConnection.created_at).desc(),
            BankConnection.created_at.desc(),
        )
    )
    return q.first()


def get_connection_by_provider_connection_id(
    db: Session,
    *,
    provider: str,
    provider_connection_id: str,
) -> Optional[BankConnection]:
    return (
        db.query(BankConnection)
        .filter(
            BankConnection.provider == provider,
            BankConnection.provider_connection_id == provider_connection_id,
        )
        .first()
    )


def create_connection(
    db: Session,
    *,
    user_id: int,
    provider: str,
    provider_connection_id: str,
) -> BankConnection:
    conn = BankConnection(
        user_id=user_id,
        provider=provider,
        provider_connection_id=provider_connection_id,
        status="active",
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return conn


def mark_connection_synced(db: Session, conn: BankConnection) -> BankConnection:
    conn.last_synced_at = datetime.now(timezone.utc)
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return conn


def start_connection_sync(db: Session, conn: BankConnection) -> bool:
    """
    ✅ Lock atomique + récupération si lock "stale" (ex: crash pendant sync).
    - On autorise à reprendre si last_sync_started_at est trop ancien.
    """
    now = datetime.now(timezone.utc)
    stale_after = now - timedelta(minutes=20)

    updated = (
        db.query(BankConnection)
        .filter(
            BankConnection.id == conn.id,
            or_(
                BankConnection.sync_in_progress == False,  # noqa: E712
                and_(
                    BankConnection.sync_in_progress == True,  # noqa: E712
                    BankConnection.last_sync_started_at.isnot(None),
                    BankConnection.last_sync_started_at < stale_after,
                ),
            ),
        )
        .update(
            {
                "sync_in_progress": True,
                "last_sync_started_at": now,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    return updated == 1


def end_connection_sync(db: Session, conn: BankConnection) -> None:
    now = datetime.now(timezone.utc)
    (
        db.query(BankConnection)
        .filter(BankConnection.id == conn.id)
        .update(
            {
                "sync_in_progress": False,
                "last_synced_at": now,
            },
            synchronize_session=False,
        )
    )
    db.commit()


def save_provider_tokens(
    db: Session,
    conn: BankConnection,
    *,
    access_token: str,
    refresh_token: Optional[str] = None,
    expires_at: Optional[datetime] = None,
) -> BankConnection:
    conn.provider_access_token = access_token
    if refresh_token is not None:
        conn.provider_refresh_token = refresh_token
    if expires_at is not None:
        conn.token_expires_at = expires_at
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return conn


# ------------------------
# Comptes bancaires
# ------------------------

def get_accounts_for_user(db: Session, user_id: int) -> List[BankAccount]:
    """
    ✅ On renvoie les comptes de la connexion Tink "avec données"
    (sinon tu vois 0 partout).
    """
    conn = get_best_tink_connection(db, user_id=user_id)
    if not conn:
        return []

    subq = (
        db.query(
            BankAccount.external_account_id,
            func.max(BankAccount.id).label("latest_id"),
        )
        .filter(
            BankAccount.user_id == user_id,
            BankAccount.bank_connection_id == conn.id,
            BankAccount.external_account_id.isnot(None),
        )
        .group_by(BankAccount.external_account_id)
        .subquery()
    )

    accounts = (
        db.query(BankAccount)
        .join(subq, BankAccount.id == subq.c.latest_id)
        .order_by(
            func.coalesce(BankAccount.current_balance, 0.0).desc(),
            BankAccount.name,
        )
        .all()
    )
    return accounts


def upsert_account(
    db: Session,
    *,
    user_id: int,
    bank_connection_id: int,
    external_account_id: str,
    name: str,
    institution_name: Optional[str],
    currency: str,
    current_balance: Optional[float],
    available_balance: Optional[float],
    account_type: str = "checking",
) -> BankAccount:
    existing = (
        db.query(BankAccount)
        .filter(
            BankAccount.user_id == user_id,
            BankAccount.external_account_id == external_account_id,
        )
        .order_by(BankAccount.id.desc())
        .first()
    )

    if existing:
        existing.bank_connection_id = bank_connection_id
        existing.name = name
        existing.institution_name = institution_name
        existing.currency = currency
        existing.current_balance = current_balance
        existing.available_balance = available_balance
        existing.account_type = account_type
        existing.is_active = True
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return existing

    acc = BankAccount(
        user_id=user_id,
        bank_connection_id=bank_connection_id,
        external_account_id=external_account_id,
        name=name,
        institution_name=institution_name,
        currency=currency,
        current_balance=current_balance,
        available_balance=available_balance,
        account_type=account_type,
        is_active=True,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    return acc


# ------------------------
# Transactions
# ------------------------

def get_transactions_for_user(
    db: Session,
    user_id: int,
    limit: int = 100,
    offset: int = 0,
    account_id: Optional[int] = None,
    only_booked: bool = False,
) -> List[Transaction]:
    """
    ✅ Par défaut, transactions de la connexion Tink "avec données".
    (Sinon tu peux tomber sur une connexion récente vide => liste vide => 0€).
    """
    q = (
        db.query(Transaction)
        .join(BankAccount, Transaction.account_id == BankAccount.id)
        .filter(Transaction.user_id == user_id)
        .filter(Transaction.is_deleted == False)  # noqa: E712
    )

    if account_id is not None:
        q = q.filter(Transaction.account_id == account_id)
    else:
        conn = get_best_tink_connection(db, user_id=user_id)
        if conn:
            q = q.filter(BankAccount.bank_connection_id == conn.id)

    q = q.order_by(Transaction.booking_date.desc(), Transaction.id.desc())
    return q.offset(offset).limit(limit).all()


def upsert_transaction(
    db: Session,
    *,
    user_id: int,
    account_id: int,
    external_transaction_id: str,
    amount: float,
    currency: str,
    description: Optional[str],
    raw_category: Optional[str],
    booking_date,
    value_date,
    is_pending: bool,
    is_deleted: bool,
    category: Optional[str] = None,
) -> Transaction:
    """
    Upsert robuste :
    - Postgres : ON CONFLICT(user_id, external_transaction_id) DO UPDATE
    - SQLite/autres : query-first
    """
    dialect = db.bind.dialect.name if db.bind is not None else ""

    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert

        stmt = (
            insert(Transaction)
            .values(
                user_id=user_id,
                account_id=account_id,
                external_transaction_id=external_transaction_id,
                amount=amount,
                currency=currency,
                description=description,
                raw_category=raw_category,
                category=category,
                booking_date=booking_date,
                value_date=value_date,
                is_pending=is_pending,
                is_deleted=is_deleted,
            )
            .on_conflict_do_update(
                index_elements=["user_id", "external_transaction_id"],
                set_=dict(
                    account_id=account_id,
                    amount=amount,
                    currency=currency,
                    description=description,
                    raw_category=raw_category,
                    category=category if category is not None else Transaction.category,
                    booking_date=booking_date,
                    value_date=value_date,
                    is_pending=is_pending,
                    is_deleted=is_deleted,
                    updated_at=datetime.now(timezone.utc),
                ),
            )
            .returning(Transaction.id)
        )

        tx_id = db.execute(stmt).scalar_one()
        db.commit()
        return db.query(Transaction).filter(Transaction.id == tx_id).one()

    existing = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.external_transaction_id == external_transaction_id,
        )
        .first()
    )

    if existing:
        existing.account_id = account_id
        existing.amount = amount
        existing.currency = currency
        existing.description = description
        existing.raw_category = raw_category
        if category is not None:
            existing.category = category
        existing.booking_date = booking_date
        existing.value_date = value_date
        existing.is_pending = is_pending
        existing.is_deleted = is_deleted
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return existing

    tx = Transaction(
        user_id=user_id,
        account_id=account_id,
        external_transaction_id=external_transaction_id,
        amount=amount,
        currency=currency,
        description=description,
        raw_category=raw_category,
        category=category,
        booking_date=booking_date,
        value_date=value_date,
        is_pending=is_pending,
        is_deleted=is_deleted,
    )
    db.add(tx)
    try:
        db.commit()
        db.refresh(tx)
        return tx
    except IntegrityError:
        db.rollback()
        existing2 = (
            db.query(Transaction)
            .filter(
                Transaction.user_id == user_id,
                Transaction.external_transaction_id == external_transaction_id,
            )
            .first()
        )
        if not existing2:
            raise

        existing2.account_id = account_id
        existing2.amount = amount
        existing2.currency = currency
        existing2.description = description
        existing2.raw_category = raw_category
        if category is not None:
            existing2.category = category
        existing2.booking_date = booking_date
        existing2.value_date = value_date
        existing2.is_pending = is_pending
        existing2.is_deleted = is_deleted
        db.add(existing2)
        db.commit()
        db.refresh(existing2)
        return existing2