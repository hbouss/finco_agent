import requests
from typing import List, Dict
from app.core.config import get_settings

settings = get_settings()

class GoCardlessClient:
    def __init__(self) -> None:
        self.base_url = settings.GOCARDLESS_BASE_URL.rstrip("/")
        self.secret_id = settings.GOCARDLESS_SECRET_ID
        self.secret_key = settings.GOCARDLESS_SECRET_KEY

    def _auth_headers(self) -> Dict[str, str]:
        return {
            "accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Basic {self._basic_auth_token()}",
        }

    def _basic_auth_token(self) -> str:
        import base64
        raw = f"{self.secret_id}:{self.secret_key}".encode("utf-8")
        return base64.b64encode(raw).decode("utf-8")

    # 1) Créer la "requisition" (session de lien bancaire)
    def create_requisition(self, user_id: int) -> Dict:
        url = f"{self.base_url}/api/v2/requisitions/"
        payload = {
            "redirect": settings.GOCARDLESS_REDIRECT_URL,
            "institution_id": "FR_BANK_ID",  # ex. "BNPAFRPPXXX", à choisir dans leur liste
            "reference": f"user-{user_id}",
        }
        resp = requests.post(url, json=payload, headers=self._auth_headers(), timeout=10)
        resp.raise_for_status()
        return resp.json()

    # 2) Récupérer les comptes d'une requisition
    def list_accounts(self, requisition_id: str) -> Dict:
        url = f"{self.base_url}/api/v2/requisitions/{requisition_id}/"
        resp = requests.get(url, headers=self._auth_headers(), timeout=10)
        resp.raise_for_status()
        return resp.json()

    # 3) Récupérer le détail d’un compte
    def get_account_details(self, account_id: str) -> Dict:
        url = f"{self.base_url}/api/v2/accounts/{account_id}/details/"
        resp = requests.get(url, headers=self._auth_headers(), timeout=10)
        resp.raise_for_status()
        return resp.json()

    # 4) Récupérer les transactions d’un compte
    def get_account_transactions(self, account_id: str) -> Dict:
        url = f"{self.base_url}/api/v2/accounts/{account_id}/transactions/"
        resp = requests.get(url, headers=self._auth_headers(), timeout=10)
        resp.raise_for_status()
        return resp.json()