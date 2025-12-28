# app/services/post_processing/envelopes_job.py
from __future__ import annotations

from typing import Iterable, Optional
from sqlalchemy.orm import Session

from app.models.banking import Transaction


# ✅ règles simples (MVP) — à adapter à tes enveloppes réelles
CATEGORY_RULES = [
    ("uber", "transport"),
    ("bolt", "transport"),
    ("sncf", "transport"),
    ("parking", "transport"),
    ("total", "transport"),

    ("carrefour", "groceries"),
    ("auchan", "groceries"),
    ("leclerc", "groceries"),
    ("lidl", "groceries"),
    ("aldi", "groceries"),

    ("restaurant", "food_outside"),
    ("mcdonald", "food_outside"),
    ("kfc", "food_outside"),
    ("deliveroo", "food_outside"),
    ("ubereats", "food_outside"),

    ("cinema", "leisure"),
    ("netflix", "leisure"),
    ("spotify", "leisure"),
]


def categorize_transactions(db: Session, *, user_id: int, tx_ids: Optional[Iterable[int]] = None) -> int:
    """
    Remplit Transaction.category (clé envelope) quand vide.
    Retourne le nombre de tx modifiées.
    """
    q = db.query(Transaction).filter(Transaction.user_id == user_id)
    if tx_ids is not None:
        q = q.filter(Transaction.id.in_(list(tx_ids)))

    updated = 0
    txs = q.all()
    for tx in txs:
        if tx.is_deleted:
            continue
        if tx.is_pending:
            # on évite d'allouer dans enveloppes tant que pending
            continue
        if tx.category:
            continue

        text = f"{tx.description or ''} {tx.raw_category or ''}".lower()

        picked = None
        for needle, cat in CATEGORY_RULES:
            if needle in text:
                picked = cat
                break

        if picked is None:
            picked = "cash_misc"  # fallback neutre

        tx.category = picked
        db.add(tx)
        updated += 1

    db.commit()
    return updated


def apply_envelopes(db: Session, *, user_id: int, tx_ids: Optional[Iterable[int]] = None) -> None:
    """
    Hook : ici tu branches ta logique d'enveloppes réelle.
    - Aujourd’hui : no-op (ou import conditionnel)
    - Demain : Celery -> task dédiée
    """
    # Exemple de branchement futur :
    # from app.services.envelopes.engine import allocate_transactions_to_envelopes
    # allocate_transactions_to_envelopes(db, user_id=user_id, tx_ids=tx_ids)
    return


def post_process_transactions(db: Session, *, user_id: int, tx_ids: Optional[Iterable[int]] = None) -> None:
    categorize_transactions(db, user_id=user_id, tx_ids=tx_ids)
    apply_envelopes(db, user_id=user_id, tx_ids=tx_ids)