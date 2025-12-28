# app/services/bank_sync.py
from __future__ import annotations

from datetime import datetime, timezone, timedelta, date
from typing import Dict, List

from sqlalchemy.orm import Session

from app.models.banking import BankConnection
from app.crud.banking import (
    start_connection_sync,
    end_connection_sync,
    upsert_account,
    upsert_transaction,
    save_provider_tokens,   # ✅ important
)
from app.services.bank_providers.tink_parsing import (
    tink_amount_to_float,
    parse_iso_dt,
    pick_description,
)
from app.services.bank_providers.gocardless_client import GoCardlessClient
from app.services.bank_providers.tink_client import TinkClient


def _parse_dt(value) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)

    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    s = str(value).strip()
    if not s:
        return datetime.now(timezone.utc)

    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        y, m, d = int(s[0:4]), int(s[5:7]), int(s[8:10])
        return datetime(y, m, d, 0, 0, 0, tzinfo=timezone.utc)

    s2 = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s2)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def _incremental_from_date(conn: BankConnection) -> date:
    now = datetime.now(timezone.utc)
    if conn.last_synced_at:
        start = conn.last_synced_at - timedelta(days=7)
    else:
        start = now - timedelta(days=90)
    return start.date()


# -----------------------------
# ✅ TINK TOKEN AUTO-REFRESH
# -----------------------------

def _ensure_tink_access_token(db: Session, conn: BankConnection, tink: TinkClient) -> str:
    """
    - Si token expire bientôt (<= 60s) => refresh
    - Sinon => utilise access token existant
    """
    if not conn.provider_access_token:
        raise RuntimeError("BankConnection Tink sans provider_access_token. Impossible de sync.")

    now = datetime.now(timezone.utc)

    # si pas de date d'expiration en DB, on tente quand même avec l'access token (MVP)
    if conn.token_expires_at is None:
        return conn.provider_access_token

    # si encore valide > 60s
    if conn.token_expires_at > now + timedelta(seconds=60):
        return conn.provider_access_token

    # sinon refresh si possible
    if not conn.provider_refresh_token:
        # fallback : on tente quand même, mais ça peut 401 si expiré
        return conn.provider_access_token

    new_tokens = tink.refresh_user_tokens(conn.provider_refresh_token)

    save_provider_tokens(
        db,
        conn,
        access_token=new_tokens["access_token"],
        refresh_token=new_tokens.get("refresh_token"),
        expires_at=new_tokens.get("expires_at"),
    )

    return new_tokens["access_token"]


# -----------------------------
# TINK SYNC
# -----------------------------

def _sync_tink(db: Session, conn: BankConnection, tink: TinkClient) -> List[int]:
    user_token = _ensure_tink_access_token(db, conn, tink)

    # 1) Comptes
    accounts = tink.get_accounts(user_token)
    account_map: Dict[str, int] = {}

    for acc in accounts:
        ext_id = acc.get("id") or acc.get("accountId")
        if not ext_id:
            continue

        name = acc.get("name") or "Compte bancaire"
        currency = acc.get("currencyCode") or acc.get("currency") or "EUR"
        institution = acc.get("financialInstitutionName") or acc.get("institutionName")

        balances = acc.get("balances") or {}
        current_balance = None
        available_balance = None

        if isinstance(balances, dict):
            cur = balances.get("current") or balances.get("booked")
            if isinstance(cur, dict):
                current_balance = tink_amount_to_float(cur.get("amount") or cur)
            else:
                current_balance = tink_amount_to_float(cur)

            av = balances.get("available")
            if isinstance(av, dict):
                available_balance = tink_amount_to_float(av.get("amount") or av)
            else:
                available_balance = tink_amount_to_float(av)

        elif isinstance(balances, list):
            for b in balances:
                btype = (b.get("balanceType") or "").lower()
                val = tink_amount_to_float(b.get("amount") or b.get("value"))
                if btype in ("booked", "current"):
                    current_balance = val
                if btype == "available":
                    available_balance = val

        if available_balance is None:
            available_balance = current_balance

        account = upsert_account(
            db,
            user_id=conn.user_id,
            bank_connection_id=conn.id,
            external_account_id=str(ext_id),
            name=name,
            institution_name=institution,
            currency=currency,
            current_balance=current_balance,
            available_balance=available_balance,
            account_type="checking",
        )
        account_map[str(ext_id)] = account.id

    # 2) Transactions
    from_d = _incremental_from_date(conn)
    upserted_ids: List[int] = []

    for tx in tink.iter_transactions(user_token, from_date=from_d, limit=250, max_pages=25):
        ext_tx_id = tx.get("id") or tx.get("transactionId")
        if not ext_tx_id:
            continue

        ext_account_id = tx.get("accountId") or tx.get("account_id") or tx.get("account")
        if ext_account_id is None:
            continue

        internal_account_id = account_map.get(str(ext_account_id))
        if not internal_account_id:
            continue

        amount_info = tx.get("amount") or {}
        amount = tink_amount_to_float(amount_info)
        if amount is None:
            continue

        currency = (
            (amount_info.get("currencyCode") if isinstance(amount_info, dict) else None)
            or (amount_info.get("currency") if isinstance(amount_info, dict) else None)
            or tx.get("currencyCode")
            or tx.get("currency")
            or "EUR"
        )

        description = pick_description(tx) or "(sans libellé)"
        raw_cat = tx.get("categorization") or tx.get("category") or tx.get("rawCategory") or tx.get("categoryType")

        booking_date = parse_iso_dt(tx.get("bookingDate") or tx.get("date") or tx.get("booking_date"))
        value_date = tx.get("valueDate") or tx.get("value_date")
        value_date_dt = parse_iso_dt(value_date) if value_date else None

        status = (tx.get("status") or "").upper()
        is_pending = bool(tx.get("pending") or tx.get("isPending") or status == "PENDING")
        is_deleted = bool(tx.get("deleted") or tx.get("isDeleted") or False)

        saved = upsert_transaction(
            db,
            user_id=conn.user_id,
            account_id=internal_account_id,
            external_transaction_id=str(ext_tx_id),
            amount=float(amount),
            currency=str(currency),
            description=description,
            raw_category=str(raw_cat) if raw_cat is not None else None,
            booking_date=booking_date,
            value_date=value_date_dt,
            is_pending=is_pending,
            is_deleted=is_deleted,
            category=None,
        )
        upserted_ids.append(saved.id)

    return upserted_ids


# -----------------------------
# GOCARDLESS SYNC (inchangé)
# -----------------------------

def _sync_gocardless(db: Session, conn: BankConnection, client: GoCardlessClient) -> List[int]:
    upserted_ids: List[int] = []
    req_data = client.list_accounts(conn.provider_connection_id)
    account_ids = req_data.get("accounts", [])

    for account_id in account_ids:
        details = client.get_account_details(account_id)
        account_info = details.get("account", {})
        balances = details.get("balances", {})

        name = account_info.get("name", "Compte bancaire")
        institution = account_info.get("institution_name")
        currency = account_info.get("currency", "EUR")

        try:
            current_balance = float(balances.get("current", 0) or 0)
        except Exception:
            current_balance = 0.0

        account = upsert_account(
            db,
            user_id=conn.user_id,
            bank_connection_id=conn.id,
            external_account_id=str(account_id),
            name=name,
            institution_name=institution,
            currency=currency,
            current_balance=current_balance,
            available_balance=None,
            account_type="checking",
        )

        txs_data = client.get_account_transactions(account_id)
        txs = txs_data.get("transactions", [])

        for tx in txs:
            ext_id = tx.get("transactionId")
            if not ext_id:
                continue

            amount_struct = tx.get("amount", {})
            amount = float(amount_struct.get("value", 0) or 0)
            currency_tx = amount_struct.get("currency", currency)

            description = tx.get("description") or tx.get("remittanceInformationUnstructured")
            booking_date = _parse_dt(tx.get("bookingDate"))

            saved = upsert_transaction(
                db,
                user_id=conn.user_id,
                account_id=account.id,
                external_transaction_id=str(ext_id),
                amount=amount,
                currency=str(currency_tx),
                description=description,
                raw_category=None,
                booking_date=booking_date,
                value_date=None,
                is_pending=False,
                is_deleted=False,
                category=None,
            )
            upserted_ids.append(saved.id)

    return upserted_ids


# -----------------------------
# PUBLIC API
# -----------------------------

def sync_bank_connection(db: Session, conn: BankConnection) -> List[int]:
    acquired = start_connection_sync(db, conn)
    if not acquired:
        return []

    try:
        if conn.provider == "tink":
            tx_ids = _sync_tink(db, conn, TinkClient())
        elif conn.provider == "gocardless":
            tx_ids = _sync_gocardless(db, conn, GoCardlessClient())
        else:
            raise RuntimeError(f"Provider bancaire non supporté: {conn.provider}")

        end_connection_sync(db, conn)
        return tx_ids
    except Exception:
        conn.sync_in_progress = False
        db.add(conn)
        db.commit()
        raise