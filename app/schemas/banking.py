from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class BankAccountBase(BaseModel):
    name: str
    institution_name: Optional[str] = None
    currency: str = "EUR"
    account_type: str = "checking"
    is_active: bool = True


class BankAccountRead(BankAccountBase):
    id: int
    current_balance: Optional[float] = None
    available_balance: Optional[float] = None

    class Config:
        from_attributes = True  # Pydantic v2 (remplace orm_mode

# 🔹 Connexion banque (BankConnection)

class BankConnectionBase(BaseModel):
    provider: str  # ex: "tink", "bridge"
    status: str    # active / revoked / error
    last_synced_at: Optional[datetime] = None


class BankConnectionRead(BankConnectionBase):
    id: int

    class Config:
        from_attributes = True


class BankConnectionStatus(BaseModel):
    """
    Vue simplifiée pour le dashboard / onboarding :
    - has_connection: au moins une connexion active
    - provider / last_synced_at facultatifs
    """
    has_connection: bool
    provider: Optional[str] = None
    last_synced_at: Optional[datetime] = None


# 🔹 Schéma pour la "session de lien" avec le provider
#    (URL que l'app mobile doit ouvrir)
class BankLinkSession(BaseModel):
    provider: str
    redirect_url: str  # URL à ouvrir dans WebView / navigateur


class TransactionCreate(BaseModel):
    """
    Schéma utilisé pour créer des transactions de test.
    - amount: montant, négatif = dépense, positif = revenu
    - category: clé qui doit matcher l'envelope.category_key pour être prise en compte
    """
    external_transaction_id: Optional[str] = None
    amount: float
    currency: Optional[str] = None
    description: Optional[str] = None
    raw_category: Optional[str] = None
    category: Optional[str] = None
    booking_date: Optional[datetime] = None
    value_date: Optional[datetime] = None
    account_id: Optional[int] = None

class TransactionRead(BaseModel):
    id: int
    account_id: int
    amount: float
    currency: str
    description: Optional[str] = None
    raw_category: Optional[str] = None
    category: Optional[str] = None
    booking_date: datetime
    value_date: Optional[datetime] = None
    is_pending: bool

    class Config:
        from_attributes = True