# app/services/bank_providers/tink_parsing.py
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional


def tink_amount_to_float(amount_obj: Any) -> Optional[float]:
    """
    Parse robuste des montants Tink (évite x100/x1000 et gère scale +/-).

    Supporte :
      - "12.34"
      - 12.34
      - {"value": "12.34"}
      - {"value": {"unscaledValue":"1234","scale":"-2"}, "currencyCode":"EUR"}
      - {"value": {"unscaledValue":"1234","scale":"2"}, "currencyCode":"EUR"}   <-- certains payloads
      - {"unscaledValue":"1234","scale":"-2"}
      - {"unscaledValue":"1234","scale":"2"}
    """
    if amount_obj is None:
        return None

    if isinstance(amount_obj, (int, float)):
        return float(amount_obj)

    if isinstance(amount_obj, str):
        try:
            return float(amount_obj)
        except ValueError:
            return None

    if not isinstance(amount_obj, dict):
        return None

    def _from_unscaled_scale(unscaled: Any, scale: Any) -> Optional[float]:
        try:
            unscaled_d = Decimal(str(unscaled))
            scale_i = int(str(scale))
        except Exception:
            return None

        # ✅ si scale = -2 => 1234 * 10^-2 = 12.34
        # ✅ si scale = 2  => 1234 / 10^2  = 12.34
        try:
            if scale_i < 0:
                val = unscaled_d * (Decimal(10) ** scale_i)
            elif scale_i > 0:
                val = unscaled_d / (Decimal(10) ** scale_i)
            else:
                val = unscaled_d
            return float(val)
        except Exception:
            return None

    # 1) amount_obj["value"]
    value = amount_obj.get("value")
    if value is not None:
        if isinstance(value, (int, float, str)):
            try:
                return float(value)
            except (TypeError, ValueError):
                pass

        if isinstance(value, dict):
            unscaled = value.get("unscaledValue")
            scale = value.get("scale")
            if unscaled is not None and scale is not None:
                parsed = _from_unscaled_scale(unscaled, scale)
                if parsed is not None:
                    return parsed

    # 2) amount_obj direct unscaled/scale
    unscaled = amount_obj.get("unscaledValue")
    scale = amount_obj.get("scale")
    if unscaled is not None and scale is not None:
        return _from_unscaled_scale(unscaled, scale)

    return None


def tink_currency_from_amount(amount_obj: Any) -> Optional[str]:
    """
    Tink peut mettre la devise ici :
      - amount.currencyCode
      - amount.currency
      - amount.value.currencyCode (rare)
    """
    if not isinstance(amount_obj, dict):
        return None
    return (
        amount_obj.get("currencyCode")
        or amount_obj.get("currency")
        or (amount_obj.get("value", {}) or {}).get("currencyCode")  # au cas où
    )


def parse_iso_dt(value: Any) -> datetime:
    """
    Supporte :
      - "YYYY-MM-DD"
      - ISO datetime avec ou sans 'Z'
    Retourne un datetime timezone-aware UTC.
    """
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

    s = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def pick_description(tx: dict) -> Optional[str]:
    """
    ✅ Tink Data v2 met très souvent le libellé ici :
      - tx.descriptions.display / tx.descriptions.original
      - tx.merchant.name
      - tx.counterpartyName / tx.counterparty.name
      - tx.description / tx.text
    """
    if not isinstance(tx, dict):
        return None

    descriptions = tx.get("descriptions")
    if isinstance(descriptions, dict):
        d = descriptions.get("display") or descriptions.get("original")
        if d:
            return str(d)

    merchant = tx.get("merchant")
    if isinstance(merchant, dict):
        m = merchant.get("name")
        if m:
            return str(m)

    counterparty = tx.get("counterparty")
    if isinstance(counterparty, dict):
        c = counterparty.get("name")
        if c:
            return str(c)

    return (
        tx.get("description")
        or tx.get("originalDescription")
        or tx.get("counterpartyName")
        or tx.get("merchantName")
        or tx.get("text")
    )


def infer_signed_amount(tx: dict, amount: float) -> float:
    """
    ✅ Applique le signe si Tink fournit DEBIT/CREDIT séparément.

    Champs possibles selon payloads :
      - type / transactionType / direction / creditDebitIndicator
    """
    if not isinstance(tx, dict):
        return amount

    direction = (
        tx.get("type")
        or tx.get("transactionType")
        or tx.get("direction")
        or tx.get("creditDebitIndicator")
        or ""
    )
    direction = str(direction).upper()

    if direction in ("DEBIT", "OUT", "OUTGOING"):
        return -abs(amount)
    if direction in ("CREDIT", "IN", "INCOMING"):
        return abs(amount)

    # fallback : si amount déjà négatif, on le garde
    return amount