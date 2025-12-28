# app/services/investments.py

from __future__ import annotations

from typing import List, Sequence, Optional
from datetime import datetime, timezone
from decimal import Decimal

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.investments import (
    InvestmentOverview,
    InvestmentRiskProfile,
    InvestmentCapacity,
    InvestmentPosition,
    InvestmentQuote,
    InvestmentSuggestion,
    InvestmentCreate,
    InvestmentRead,
)
from app.models.budget import Budget
from app.models.investments import Investment  # 👈 vrai modèle
from app.schemas.analysis import BudgetAnalysis
from app.services.analysis import analyze_budget_for_month


# -------------------------------------------------------------------
# Helpers dates
# -------------------------------------------------------------------

def _get_current_month_range() -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)
    year = now.year
    month = now.month

    start = datetime(year, month, 1, tzinfo=timezone.utc)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, month + 1, 1, tzinfo=timezone.utc)

    return start, end


# -------------------------------------------------------------------
# 1) PROFIL DE RISQUE
# -------------------------------------------------------------------

def get_risk_profile_for_user(
    user_id: int,
    db: Session,
) -> Optional[InvestmentRiskProfile]:
    # TODO: plus tard, lire une vraie table "investment_profile"
    return InvestmentRiskProfile(
        code="balanced",
        label="Profil équilibré",
        description=(
            "Tu cherches un équilibre entre sécurité et performance, "
            "avec une partie en ETF diversifiés et une partie en actions de qualité."
        ),
    )


# -------------------------------------------------------------------
# 2) CAPACITY = budgets + enveloppes + cash + vrais investissements
# -------------------------------------------------------------------

def compute_capacity_for_user(
    user_id: int,
    db: Session,
) -> InvestmentCapacity:
    budgets: List[Budget] = (
        db.query(Budget)
        .filter(Budget.user_id == user_id)
        .order_by(Budget.year.desc(), Budget.month.desc())
        .limit(3)
        .all()
    )

    if not budgets:
        return InvestmentCapacity(
            can_invest=False,
            recommended_monthly_amount=0.0,
            already_invested_this_month=0.0,
            currency="EUR",
        )

    currency = budgets[0].currency

    deltas: List[float] = []
    for b in budgets:
        analysis: BudgetAnalysis = analyze_budget_for_month(
            db=db,
            user_id=user_id,
            budget=b,
        )
        deltas.append(analysis.total_delta)

    avg_delta = sum(deltas) / len(deltas) if deltas else 0.0
    surplus_moyen = max(0.0, avg_delta)

    start_month, end_month = _get_current_month_range()
    inv_rows: List[Investment] = (
        db.query(Investment)
        .filter(
            Investment.user_id == user_id,
            Investment.created_at >= start_month,
            Investment.created_at < end_month,
        )
        .all()
    )

    already_invested_dec = sum(
        Decimal(str(inv.amount_invested)) for inv in inv_rows if inv.amount_invested
    )
    already_invested = float(already_invested_dec)

    if surplus_moyen <= 0:
        return InvestmentCapacity(
            can_invest=False,
            recommended_monthly_amount=0.0,
            already_invested_this_month=already_invested,
            currency=currency,
        )

    max_safe = round(surplus_moyen * 0.40, 2)
    recommended = round(surplus_moyen * 0.25, 2)

    can_invest = recommended >= 50.0

    if already_invested >= max_safe:
        can_invest = False
        recommended = 0.0

    if not can_invest:
        recommended = 0.0

    return InvestmentCapacity(
        can_invest=can_invest,
        recommended_monthly_amount=recommended,
        already_invested_this_month=already_invested,
        currency=currency,
    )


# -------------------------------------------------------------------
# 3) POSITIONS : branchées sur ta table Investment
# -------------------------------------------------------------------

def get_positions_for_user(
    user_id: int,
    db: Session,
) -> List[InvestmentPosition]:
    inv_rows: List[Investment] = (
        db.query(Investment)
        .filter(Investment.user_id == user_id)
        .order_by(Investment.created_at.asc())
        .all()
    )

    positions: List[InvestmentPosition] = []

    for inv in inv_rows:
        avg_price = Decimal(str(inv.avg_buy_price))
        qty = Decimal(str(inv.quantity))
        current_price = avg_price  # pour l’instant
        current_value = (current_price * qty).quantize(Decimal("0.01"))

        pnl_abs = Decimal("0")
        pnl_pct = Decimal("0")

        positions.append(
            InvestmentPosition(
                id=inv.id,
                symbol=inv.symbol,
                name=inv.name,
                currency=inv.currency,
                quantity=float(qty),
                avg_buy_price=float(avg_price),
                current_price=float(current_price),
                current_value=float(current_value),
                pnl_abs=float(pnl_abs),
                pnl_pct=float(pnl_pct),
                asset_type=getattr(inv, "asset_type", "financial"),  # 👈 important
            )
        )

    return positions


# -------------------------------------------------------------------
# 4) Suggestions selon profil + capacity
# -------------------------------------------------------------------

def build_suggestions_for_user(
    risk_profile: Optional[InvestmentRiskProfile],
    capacity: Optional[InvestmentCapacity],
) -> List[InvestmentSuggestion]:
    if not capacity or not capacity.can_invest or capacity.recommended_monthly_amount <= 0:
        return []

    portfolio_currency = capacity.currency
    code = risk_profile.code if risk_profile else "balanced"

    if code == "conservative":
        base = [
            ("EUNA", "ETF Obligations Europe", "Obligations", "low", 3.0),
            ("EUSTX50", "ETF Eurostoxx 50", "ETF Actions Europe", "medium", 5.0),
        ]
    elif code == "aggressive":
        base = [
            ("QQQ", "Invesco Nasdaq 100", "ETF Tech US", "high", 8.0),
            ("BTC-USD", "Bitcoin", "Crypto", "high", 15.0),
        ]
    else:  # balanced
        base = [
            ("VWCE", "Vanguard FTSE All-World UCITS", "ETF Monde", "medium", 6.5),
            ("EUSTX50", "ETF Eurostoxx 50", "ETF Actions Europe", "medium", 5.0),
        ]

    suggestions: List[InvestmentSuggestion] = []
    for idx, (symbol, name, category, vol, expected) in enumerate(base, start=1):
        suggestions.append(
            InvestmentSuggestion(
                id=idx,
                symbol=symbol,
                name=name,
                category=category,
                currency=portfolio_currency,
                expected_return_pct=expected,
                volatility_level=vol,
            )
        )
    return suggestions


# -------------------------------------------------------------------
# 5) Données marché (Finnhub)
# -------------------------------------------------------------------

settings = get_settings()
FINNHUB_API_KEY = settings.finnhub_api_key
FINNHUB_BASE_URL = "https://finnhub.io/api/v1"

# mapping FinCo -> Finnhub
FINNHUB_SYMBOL_MAP = {
    "VWCE": ("VT", "Vanguard Total World Stock ETF"),
    "EUSTX50": ("FEZ", "SPDR Euro Stoxx 50 ETF"),
}


async def fetch_market_quotes(symbols: Sequence[str]) -> List[InvestmentQuote]:
    if not symbols:
        return []

    if not FINNHUB_API_KEY:
        print("[Finnhub] Pas de FINNHUB_API_KEY, retour de quotes neutres")
        return [
            InvestmentQuote(
                symbol=s,
                name=s,
                currency="EUR",
                last_price=0.0,
                change_abs=0.0,
                change_pct=0.0,
            )
            for s in symbols
        ]

    quotes: List[InvestmentQuote] = []

    async with httpx.AsyncClient(timeout=5.0) as client:
        for symbol in symbols:
            api_symbol, display_name = FINNHUB_SYMBOL_MAP.get(
                symbol,
                (symbol, symbol),
            )

            try:
                r = await client.get(
                    f"{FINNHUB_BASE_URL}/quote",
                    params={"symbol": api_symbol, "token": FINNHUB_API_KEY},
                )
                r.raise_for_status()
                data = r.json()

                last_price = float(data.get("c") or 0.0)
                prev_close = float(data.get("pc") or 0.0)
                change = last_price - prev_close
                change_pct = (change / prev_close * 100) if prev_close else 0.0

                print(f"[Finnhub] {symbol} via {api_symbol} → c={last_price}, pc={prev_close}")

                quotes.append(
                    InvestmentQuote(
                        symbol=symbol,
                        name=display_name,
                        currency="EUR",
                        last_price=last_price,
                        change_abs=round(change, 2),
                        change_pct=round(change_pct, 2),
                    )
                )
            except Exception as e:
                print(f"[Finnhub] erreur sur {symbol} via {api_symbol}: {e}")
                quotes.append(
                    InvestmentQuote(
                        symbol=symbol,
                        name=display_name,
                        currency="EUR",
                        last_price=0.0,
                        change_abs=0.0,
                        change_pct=0.0,
                    )
                )

    return quotes


# -------------------------------------------------------------------
# 6) Fonction principale /investments/overview
# -------------------------------------------------------------------

async def build_investment_overview_for_user(
    user_id: int,
    db: Session,
) -> InvestmentOverview:
    risk_profile = get_risk_profile_for_user(user_id, db)
    capacity = compute_capacity_for_user(user_id, db)
    positions = get_positions_for_user(user_id, db)
    suggestions = build_suggestions_for_user(risk_profile, capacity)

    symbols = {
        p.symbol for p in positions
        if getattr(p, "asset_type", "financial") == "financial"
    }
    symbols.update(s.symbol for s in suggestions)

    quotes = await fetch_market_quotes(sorted(symbols))

    portfolio_value = sum(p.current_value for p in positions)

    return InvestmentOverview(
        portfolio_value=portfolio_value,
        portfolio_currency=capacity.currency if capacity else "EUR",
        risk_profile=risk_profile,
        capacity=capacity,
        positions=positions,
        watched_quotes=quotes,
        suggestions=suggestions,
    )


# -------------------------------------------------------------------
# 7) Hook coach
# -------------------------------------------------------------------

def _notify_coach_of_new_investment(
    user_id: int,
    db: Session,
    investment: Investment,
) -> None:
    # TODO plus tard : créer un événement dans la conversation coach
    return None


# -------------------------------------------------------------------
# 8) Création d’un investissement (POST /investments)
# -------------------------------------------------------------------

async def create_investment_for_user(
    user_id: int,
    db: Session,
    payload: InvestmentCreate,
    is_premium: Optional[bool] = None,
) -> InvestmentRead:
    """
    - Vérifie Premium (si is_premium est explicitement False)
    - Vérifie la capacity (budgets + enveloppes + investissements du mois)
    - Crée un Investment
    - Notifie le coach
    """

    # 0) Gating Premium : uniquement si on sait que l'user n'est PAS premium
    if is_premium is False:
        raise HTTPException(
            status_code=403,
            detail="FinCo Premium est requis pour créer des investissements.",
        )

    # 1) Capacity actuelle
    capacity = compute_capacity_for_user(user_id, db)

    if not capacity.can_invest:
        raise HTTPException(
            status_code=400,
            detail=(
                "Pour le moment, ton budget ne permet pas d’investir "
                "sans mettre en risque ton équilibre financier. "
                "Optimise d’abord tes dépenses et tes enveloppes."
            ),
        )

    # 2) Vérifie qu’on ne dépasse pas trop la reco
    new_total = capacity.already_invested_this_month + payload.amount_invested
    safe_ceiling = (
        capacity.recommended_monthly_amount * 1.5
        if capacity.recommended_monthly_amount > 0
        else 0.0
    )

    if safe_ceiling and new_total > safe_ceiling:
        raise HTTPException(
            status_code=400,
            detail=(
                "Le montant que tu veux investir dépasse largement ce que "
                "ton budget permet ce mois-ci. Diminue le montant ou "
                "rééquilibre tes enveloppes avant d’investir plus."
            ),
        )

    # 3) Création de l’investissement
    now = datetime.now(timezone.utc)

    inv = Investment(
        user_id=user_id,
        symbol=payload.symbol,
        name=payload.name,
        currency=payload.currency,
        amount_invested=payload.amount_invested,
        quantity=payload.quantity,
        avg_buy_price=payload.avg_buy_price,
        created_at=now,
    )

    db.add(inv)
    db.commit()
    db.refresh(inv)

    # 4) Hook coach
    try:
        _notify_coach_of_new_investment(user_id, db, inv)
    except Exception as e:
        print("coach notify error", e)

    # 5) Retour API
    return InvestmentRead.from_orm(inv)