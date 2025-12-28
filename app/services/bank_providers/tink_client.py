# app/services/bank_providers/tink_client.py
from __future__ import annotations

import json
import random
import time
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterator, Optional, TypedDict

import httpx

from app.core.config import get_settings

settings = get_settings()


class TinkTokenResponse(TypedDict, total=False):
    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str
    scope: str


class TinkTokens(TypedDict, total=False):
    access_token: str
    refresh_token: Optional[str]
    expires_at: Optional[datetime]


class TinkClient:
    """
    Client minimal pour Tink (sandbox ou prod) :
    - créer session Tink Link
    - exchange code -> user tokens (access + refresh + expires)
    - refresh access token
    - lire comptes & transactions (avec pagination)
    - retry/backoff réseau (429/5xx/timeouts)
    """

    def __init__(self) -> None:
        self.client_id = settings.TINK_CLIENT_ID
        self.client_secret = settings.TINK_CLIENT_SECRET
        self.base_url = "https://api.tink.com"

        # réglages retry/backoff "minimal-prod"
        self.max_retries = 4
        self.backoff_base = 0.6  # secondes
        self.backoff_cap = 6.0   # secondes

    # ----------------------------
    # Low-level request with retry
    # ----------------------------

    def _request(self, method: str, url: str, *, headers=None, params=None, data=None, json_body=None, timeout=15.0) -> httpx.Response:
        last_exc: Optional[Exception] = None

        for attempt in range(1, self.max_retries + 1):
            try:
                resp = httpx.request(
                    method,
                    url,
                    headers=headers,
                    params=params,
                    data=data,
                    json=json_body,
                    timeout=timeout,
                )

                # Retry on rate-limit + transient server errors
                if resp.status_code in (429, 500, 502, 503, 504):
                    # Retry-After si présent
                    retry_after = resp.headers.get("Retry-After")
                    if retry_after:
                        try:
                            sleep_s = float(retry_after)
                        except Exception:
                            sleep_s = None
                    else:
                        sleep_s = None

                    if attempt < self.max_retries:
                        if sleep_s is None:
                            # backoff exponentiel + jitter
                            sleep_s = min(self.backoff_cap, self.backoff_base * (2 ** (attempt - 1)))
                            sleep_s = sleep_s * (0.85 + random.random() * 0.3)
                        time.sleep(sleep_s)
                        continue

                resp.raise_for_status()
                return resp

            except (httpx.TimeoutException, httpx.NetworkError) as e:
                last_exc = e
                if attempt < self.max_retries:
                    sleep_s = min(self.backoff_cap, self.backoff_base * (2 ** (attempt - 1)))
                    sleep_s = sleep_s * (0.85 + random.random() * 0.3)
                    time.sleep(sleep_s)
                    continue
                raise

            except httpx.HTTPStatusError as e:
                # On ne retry pas sur 4xx "fonctionnels" hors 429
                last_exc = e
                raise

        # normalement inatteignable
        if last_exc:
            raise last_exc
        raise RuntimeError("TinkClient request failed")

    # ----------------------------
    # OAuth
    # ----------------------------

    def _get_client_access_token(self, scope: str) -> str:
        url = f"{self.base_url}/api/v1/oauth/token"
        data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "client_credentials",
            "scope": scope,
        }
        resp = self._request("POST", url, data=data, timeout=10.0)
        return resp.json()["access_token"]

    def create_session(self, external_reference: str) -> str:
        access_token = self._get_client_access_token("link-session:write")
        url = f"{self.base_url}/link/v1/session"
        headers = {"Authorization": f"Bearer {access_token}"}
        payload = {"externalReference": external_reference}
        resp = self._request("POST", url, headers=headers, json_body=payload, timeout=10.0)
        return resp.json()["sessionId"]

    def exchange_code_for_user_tokens(self, code: str) -> TinkTokens:
        """
        Authorization code -> access_token (+ refresh_token + expires_in si Tink les renvoie)
        """
        url = f"{self.base_url}/api/v1/oauth/token"
        data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.TINK_REDIRECT_URI,
        }

        resp = self._request("POST", url, data=data, timeout=10.0)
        body: TinkTokenResponse = resp.json()

        tokens: TinkTokens = {
            "access_token": body.get("access_token", ""),
            "refresh_token": body.get("refresh_token"),
            "expires_at": None,
        }

        expires_in = body.get("expires_in")
        if isinstance(expires_in, int) and expires_in > 0:
            tokens["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

        return tokens

    def exchange_code_for_user_token(self, code: str) -> str:
        """
        Backward-compatible (ton ancien code).
        """
        tokens = self.exchange_code_for_user_tokens(code)
        return tokens["access_token"]

    def refresh_user_tokens(self, refresh_token: str) -> TinkTokens:
        """
        Refresh -> nouveau access token (+ éventuellement nouveau refresh token + expires_in).
        """
        url = f"{self.base_url}/api/v1/oauth/token"
        data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }

        resp = self._request("POST", url, data=data, timeout=10.0)
        body: TinkTokenResponse = resp.json()

        tokens: TinkTokens = {
            "access_token": body.get("access_token", ""),
            "refresh_token": body.get("refresh_token") or refresh_token,
            "expires_at": None,
        }

        expires_in = body.get("expires_in")
        if isinstance(expires_in, int) and expires_in > 0:
            tokens["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

        return tokens

    # ----------------------------
    # Banking data
    # ----------------------------

    def get_accounts(self, user_access_token: str) -> list[dict]:
        url = f"{self.base_url}/api/v1/accounts/list"
        headers = {"Authorization": f"Bearer {user_access_token}"}
        params = {"include": "balances"}

        resp = self._request("GET", url, headers=headers, params=params, timeout=10.0)
        data = resp.json()

        print("[TINK] /accounts/list payload =")
        print(json.dumps(data, indent=2)[:2000])

        return data.get("accounts") or []

    def get_transactions(
        self,
        user_access_token: str,
        *,
        from_date: Optional[date] = None,
        limit: int = 250,
        page_token: Optional[str] = None,
    ) -> dict:
        url = f"{self.base_url}/data/v2/transactions"
        headers = {"Authorization": f"Bearer {user_access_token}"}
        params: Dict[str, str] = {"pageSize": str(limit)}

        if from_date is not None:
            params["from"] = from_date.isoformat()
        if page_token:
            params["pageToken"] = page_token

        resp = self._request("GET", url, headers=headers, params=params, timeout=15.0)
        return resp.json()

    def iter_transactions(
        self,
        user_access_token: str,
        *,
        from_date: Optional[date] = None,
        limit: int = 250,
        max_pages: int = 25,
    ) -> Iterator[dict]:
        token: Optional[str] = None
        pages = 0

        while pages < max_pages:
            body = self.get_transactions(
                user_access_token,
                from_date=from_date,
                limit=limit,
                page_token=token,
            )

            txs = body.get("transactions") or []
            for tx in txs:
                yield tx

            token = body.get("nextPageToken")
            pages += 1
            if not token:
                break