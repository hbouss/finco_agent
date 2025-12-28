# app/api/v1/banking.py
from typing import List, Optional
from urllib.parse import urlencode
import hmac
import hashlib

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Request, Header
from sqlalchemy.orm import Session

from app.db.session import get_db, SessionLocal  # ✅ important pour background task (voir plus bas)
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.banking import (
    BankAccountRead,
    TransactionRead,
    BankConnectionRead,
    BankConnectionStatus,
    BankLinkSession,
)

from app.crud.banking import (
    get_accounts_for_user,
    get_transactions_for_user,
    get_user_connections,
    get_latest_connection,
    get_connection_by_provider_connection_id,  # ✅ ajouté dans les étapes précédentes
    get_latest_provider_connection,
)

from app.core.config import get_settings
from app.services.bank_providers.tink_client import TinkClient

# ✅ nouveaux services
from app.services.bank_sync import sync_bank_connection
from app.services.post_processing.envelopes_job import post_process_transactions
from app.models.banking import BankConnection

router = APIRouter(prefix="/banking", tags=["banking"])
settings = get_settings()

def _verify_tink_signature(raw_body: bytes, signature: Optional[str]) -> None:
    """
    Vérification HMAC simple si TINK_WEBHOOK_SECRET est défini.
    Sinon, on laisse passer (utile en dev/sandbox).
    """
    secret = getattr(settings, "TINK_WEBHOOK_SECRET", None)
    if not secret:
        return

    if not signature:
        raise HTTPException(status_code=401, detail="Missing webhook signature")

    computed = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()

    sig = signature.replace("sha256=", "").strip()
    if not hmac.compare_digest(sig, computed):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")


def _resolve_tink_connection(db: Session, payload: dict) -> Optional[BankConnection]:
    """
    On tente de retrouver la BankConnection à partir du payload webhook.

    Priorités :
    1) credentialsId (très probable côté Tink)
    2) externalReference (si tu l’utilises)
    3) fallback : parse "user-123" si externalReference = "user-123"
    """
    credentials_id = payload.get("credentialsId") or payload.get("credentials_id")
    if credentials_id:
        conn = get_connection_by_provider_connection_id(
            db,
            provider="tink",
            provider_connection_id=str(credentials_id),
        )
        if conn:
            return conn

    external_ref = payload.get("externalReference") or payload.get("external_reference")
    if external_ref:
        # si tu avais stocké provider_connection_id = externalReference
        conn = get_connection_by_provider_connection_id(
            db,
            provider="tink",
            provider_connection_id=str(external_ref),
        )
        if conn:
            return conn

        # fallback si externalReference = "user-123"
        if str(external_ref).startswith("user-"):
            try:
                user_id = int(str(external_ref).split("-", 1)[1])
                return get_latest_connection(db, user_id=user_id)
            except Exception:
                return None

    return None


def _run_sync_and_postprocess(connection_id: int) -> None:
    """
    Background task (MVP sans Celery) :
    - ouvre une session DB
    - sync incrémentale
    - post-traitement enveloppes (catégorisation / allocation)
    """
    db = SessionLocal()
    try:
        conn = db.query(BankConnection).filter(BankConnection.id == connection_id).first()
        if not conn:
            return

        tx_ids = sync_bank_connection(db, conn)
        post_process_transactions(db, user_id=conn.user_id, tx_ids=tx_ids)
    finally:
        db.close()

# ------------------------
# Connexions bancaires
# ------------------------

@router.get("/connections", response_model=List[BankConnectionRead])
def list_connections(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    return get_user_connections(db, user_id=current_user.id)


@router.get("/status", response_model=BankConnectionStatus)
def get_bank_status(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    conn = get_latest_connection(db, user_id=current_user.id)
    if not conn:
        return BankConnectionStatus(has_connection=False)

    return BankConnectionStatus(
        has_connection=True,
        provider=conn.provider,
        last_synced_at=conn.last_synced_at,
    )


@router.post("/link-session", response_model=BankLinkSession)
def create_link_session(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    """
    Crée une session Tink Link (sandbox) et renvoie l'URL à ouvrir dans l'app.
    """

    client = TinkClient()

    try:
        session_id = client.create_session(external_reference=f"user-{current_user.id}")
    except Exception as e:
        # Important pour débugger les erreurs de scope / auth côté Tink
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=502, detail="Erreur agrégateur bancaire (session)")

    # Construction de l'URL Tink Link:
    # on suit la doc: ...connect-accounts?...&session_id={SESSION_ID}
    query = {
        "client_id": settings.TINK_CLIENT_ID,
        "redirect_uri": settings.TINK_REDIRECT_URI,
        "market": settings.TINK_MARKET,
        "locale": settings.TINK_LOCALE,
        # les scopes produits que tu veux utiliser
        "scope": "accounts:read,transactions:read",
        # pour retrouver ton user côté callback
        "state": f"user-{current_user.id}",
        # flag sandbox
        "test": "true",
        "session_id": session_id,
    }

    qs = urlencode(query)
    redirect_url = f"https://link.tink.com/1.0/transactions/connect-accounts?{qs}"

    return BankLinkSession(
        provider="tink",
        redirect_url=redirect_url,
    )


# ------------------------
# Comptes
# ------------------------

@router.get("/accounts", response_model=List[BankAccountRead])
def list_accounts(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    accounts = get_accounts_for_user(db, user_id=current_user.id)
    return accounts


# ------------------------
# Transactions
# ------------------------

@router.get("/transactions", response_model=List[TransactionRead])
def list_transactions(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
    limit: int = 100,
    offset: int = 0,
    account_id: Optional[int] = None,
    only_booked: bool = False,   # ✅ NEW
):
    txs = get_transactions_for_user(
        db,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        account_id=account_id,
        only_booked=only_booked,
    )
    return txs


@router.post("/webhooks/tink")
async def tink_webhook(
    request: Request,
    background: BackgroundTasks,
    x_tink_signature: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """
    Endpoint appelé par Tink lors d’un événement (nouvelle transaction, update, etc.)
    - Pas d’auth user ici (c’est Tink qui appelle).
    - On fait idempotent : si sync déjà en cours => pas grave.
    """
    raw = await request.body()
    _verify_tink_signature(raw, x_tink_signature)

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    conn = _resolve_tink_connection(db, payload)
    if not conn:
        # On renvoie 200 pour éviter retries infinis, mais on ignore.
        return {"ok": True, "ignored": True}

    # ✅ lancer la sync + postprocess en tâche de fond
    background.add_task(_run_sync_and_postprocess, conn.id)
    return {"ok": True}


@router.post("/sync-now")
def sync_now(
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    conn = get_latest_provider_connection(db, user_id=current_user.id, provider="tink")
    if not conn:
        raise HTTPException(status_code=404, detail="Aucune connexion Tink")

    background.add_task(_run_sync_and_postprocess, conn.id)
    return {"ok": True, "queued": True}