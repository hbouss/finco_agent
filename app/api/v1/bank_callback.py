# app/api/v1/bank_callback.py
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.banking import BankConnection
from app.services.bank_providers.gocardless_client import GoCardlessClient
from app.services.bank_sync import _sync_accounts_and_transactions_for_connection

router = APIRouter(prefix="/banking/callback", tags=["banking-callback"])


@router.get("/gocardless")
def gocardless_callback(
    request: Request,
    db: Session = Depends(get_db),
):
    requisition_id = request.query_params.get("requisition_id")
    if not requisition_id:
        raise HTTPException(status_code=400, detail="Missing requisition_id")

    conn = (
        db.query(BankConnection)
        .filter(
            BankConnection.provider == "gocardless",
            BankConnection.provider_connection_id == requisition_id,
        )
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="BankConnection introuvable")

    client = GoCardlessClient()

    # 1) Marquer la connexion comme active
    conn.status = "active"
    db.add(conn)
    db.commit()
    db.refresh(conn)

    # 2) Charger les comptes et transactions
    _sync_accounts_and_transactions_for_connection(db, conn, client)

    # 3) Plus tard : redirection vers ton front
    return {"status": "ok"}