# app/api/v1/banking_callback_tink.py
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db.session import get_db, SessionLocal
from app.models.banking import BankConnection
from app.services.bank_providers.tink_client import TinkClient

from app.crud.banking import save_provider_tokens  # ✅
from app.services.bank_sync import sync_bank_connection
from app.services.post_processing.envelopes_job import post_process_transactions
from app.services.bootstrap_budget import bootstrap_budget_for_user

router = APIRouter(prefix="/banking/tink", tags=["banking-callback"])


def _run_initial_sync_pipeline(connection_id: int) -> None:
    db = SessionLocal()
    try:
        conn = db.query(BankConnection).filter(BankConnection.id == connection_id).first()
        if not conn:
            return

        tx_ids = sync_bank_connection(db, conn)
        post_process_transactions(db, user_id=conn.user_id, tx_ids=tx_ids)
        bootstrap_budget_for_user(db, user_id=conn.user_id)
    finally:
        db.close()


@router.get("/callback", response_class=HTMLResponse)
def tink_callback(
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    params = request.query_params

    code: Optional[str] = params.get("code")
    credentials_id: Optional[str] = params.get("credentialsId") or params.get("credentials_id")
    state: Optional[str] = params.get("state")

    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing code or state")
    if not state.startswith("user-"):
        raise HTTPException(status_code=400, detail="Invalid state")

    try:
        user_id = int(state.split("-", 1)[1])
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user id in state")

    client = TinkClient()

    # ✅ exchange -> access + refresh + expires_at
    try:
        tokens = client.exchange_code_for_user_tokens(code)
    except Exception:
        raise HTTPException(status_code=502, detail="Erreur Tink (exchange code)")

    provider_conn_id = credentials_id or f"user-{user_id}"

    conn = (
        db.query(BankConnection)
        .filter(BankConnection.user_id == user_id, BankConnection.provider == "tink")
        .first()
    )

    if conn is None:
        conn = BankConnection(
            user_id=user_id,
            provider="tink",
            provider_connection_id=provider_conn_id,
            status="active",
            sync_in_progress=False,
        )
        db.add(conn)
        db.commit()
        db.refresh(conn)
    else:
        conn.status = "active"
        conn.provider_connection_id = provider_conn_id
        conn.sync_in_progress = False
        db.add(conn)
        db.commit()
        db.refresh(conn)

    # ✅ stocker tokens (access + refresh + expires)
    save_provider_tokens(
        db,
        conn,
        access_token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token"),
        expires_at=tokens.get("expires_at"),
    )

    background.add_task(_run_initial_sync_pipeline, conn.id)

    html = """
    <html>
      <head><title>Connexion bancaire réussie</title></head>
      <body style="font-family: -apple-system, system-ui; padding: 24px;">
        <h2>✅ Connexion bancaire réussie</h2>
        <p>Tu peux maintenant revenir dans l'application FinCo Agent.</p>
        <p>La synchronisation et le classement démarrent maintenant.</p>
      </body>
    </html>
    """
    return HTMLResponse(content=html, status_code=200)