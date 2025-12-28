from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List
from collections import defaultdict
from sqlalchemy.orm import Session

from app.models.budget import Budget, Envelope
from app.models.banking import Transaction
from app.models.cash import CashExpense  # ✅ nouveau
from app.schemas.analysis import BudgetAnalysis, EnvelopeAnalysis


def _get_month_date_range(year: int, month: int) -> tuple[datetime, datetime]:
    """Renvoie (start, end) pour un mois donné en UTC."""
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, month + 1, 1, tzinfo=timezone.utc)
    return start, end


def analyze_budget_for_month(
    db: Session,
    *,
    user_id: int,
    budget: Budget,
) -> BudgetAnalysis:
    """
    Cerveau "logique" : lit les transactions du mois de ce budget,
    recalcule les montants dépensés par enveloppe (CB + cash),
    met à jour spent_amount, et produit une analyse + suggestions.
    """

    # 1) Enveloppes de ce budget
    envelopes: List[Envelope] = (
        db.query(Envelope)
        .filter(
            Envelope.user_id == user_id,
            Envelope.budget_id == budget.id,
        )
        .order_by(Envelope.id.asc())
        .all()
    )

    if not envelopes:
        return BudgetAnalysis(
            budget_id=budget.id,
            year=budget.year,
            month=budget.month,
            currency=budget.currency,
            total_planned=0.0,
            total_spent=0.0,
            total_delta=0.0,
            status="ok",
            envelopes=[],
            suggestions=["Aucune enveloppe définie pour ce budget."],
        )

        # 🔹 Toutes les category_key couvertes par des enveloppes
    known_category_keys = {env.category_key for env in envelopes}

    # 2) Transactions bancaires du mois
    start, end = _get_month_date_range(budget.year, budget.month)

    transactions: List[Transaction] = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.booking_date >= start,
            Transaction.booking_date < end,
            Transaction.is_deleted == False,  # noqa: E712
        )
        .all()
    )

    per_category_spent: Dict[str, Decimal] = {}

    for tx in transactions:
        amount = Decimal(tx.amount)

        # on considère les dépenses en montants négatifs
        if amount >= 0:
            continue

        expense = -amount
        cat_key = tx.category or tx.raw_category
        if not cat_key:
            continue

        if cat_key not in per_category_spent:
            per_category_spent[cat_key] = Decimal("0")

        per_category_spent[cat_key] += expense

    # 3) ✅ Ajouter les dépenses CASH du mois
    #    On suppose que CashExpense.expense_date est un date (YYYY-MM-DD)
    start_date = start.date()
    end_date = end.date()  # exclusif

    cash_expenses: List[CashExpense] = (
        db.query(CashExpense)
        .filter(
            CashExpense.user_id == user_id,
            CashExpense.expense_date >= start_date,
            CashExpense.expense_date < end_date,
        )
        .all()
    )

    for ce in cash_expenses:
        # ce.amount est déjà un montant "positif" dépensé
        expense = Decimal(str(ce.amount))
        if expense <= 0:
            continue

        cat_key = ce.category_key or "cash_misc"

        if cat_key not in per_category_spent:
            per_category_spent[cat_key] = Decimal("0")

        per_category_spent[cat_key] += expense

    # 4) Construire l'analyse par enveloppe
    envelope_analyses: List[EnvelopeAnalysis] = []

    total_planned = Decimal("0")
    total_spent = Decimal("0")

    for envelope in envelopes:
        planned = Decimal(envelope.planned_amount)
        spent = per_category_spent.get(envelope.category_key, Decimal("0"))

        envelope.spent_amount = float(spent)
        db.add(envelope)

        total_planned += planned
        total_spent += spent

        if planned == 0:
            ratio = Decimal("0")
        else:
            ratio = spent / planned

        if ratio < Decimal("0.9"):
            status = "ok"
        elif ratio <= Decimal("1.0"):
            status = "warning"
        else:
            status = "over"

        delta = planned - spent  # positif = encore du budget

        envelope_analyses.append(
            EnvelopeAnalysis(
                envelope_id=envelope.id,
                name=envelope.name,
                category_key=envelope.category_key,
                planned_amount=float(planned),
                spent_amount=float(spent),
                status=status,
                delta=float(delta),
                delta_percentage=float(ratio * 100) if planned > 0 else 0.0,
            )
        )

    # 🔹 Dépenses sur des catégories sans enveloppe → "Autres"
    unknown_spent = sum(
        amount
        for cat_key, amount in per_category_spent.items()
        if cat_key not in known_category_keys
    )

    if unknown_spent > 0:
        # on considère que tout ce qui n'est pas budgété = dépassement
        total_spent += unknown_spent

        envelope_analyses.append(
            EnvelopeAnalysis(
                envelope_id=0,  # pas de vraie enveloppe en BDD
                name="Autres dépenses (hors enveloppes)",
                category_key="other_unknown",
                planned_amount=0.0,
                spent_amount=float(unknown_spent),
                status="over",
                delta=float(-unknown_spent),
                delta_percentage=0.0,
            )
        )

    db.commit()

    total_delta = total_planned - total_spent

    # 5) Statut global
    if total_planned == 0:
        global_status = "ok"
    else:
        global_ratio = total_spent / total_planned
        if global_ratio < Decimal("0.9"):
            global_status = "ok"
        elif global_ratio <= Decimal("1.0"):
            global_status = "warning"
        else:
            global_status = "over"

    # 6) Suggestions
    suggestions: List[str] = []

    over_envelopes = [e for e in envelope_analyses if e.status == "over"]
    warning_envelopes = [e for e in envelope_analyses if e.status == "warning"]
    cool_envelopes = [e for e in envelope_analyses if e.status == "ok"]

    if over_envelopes:
        for env in over_envelopes:
            suggestions.append(
                f"Tu as dépassé l'enveloppe '{env.name}' de {abs(env.delta):.2f} €. "
                f"Tu peux compenser en réduisant les dépenses dans les catégories moins critiques ce mois-ci."
            )

    if warning_envelopes:
        for env in warning_envelopes:
            suggestions.append(
                f"L'enveloppe '{env.name}' est à {env.delta_percentage:.1f}% de son budget. "
                f"Ralentis un peu sur cette catégorie pour éviter de la dépasser."
            )

    for env in cool_envelopes:
        if env.delta_percentage < 50.0 and env.planned_amount > 0:
            suggestions.append(
                f"L'enveloppe '{env.name}' n'a utilisé qu'environ {env.delta_percentage:.1f}% de son budget. "
                f"Tu pourrais réduire légèrement ce budget et augmenter ton épargne ou un autre projet."
            )

    if not suggestions:
        suggestions.append(
            "Tes enveloppes sont globalement bien équilibrées pour ce mois. Continue comme ça !"
        )

    # 7) 🔎 Résumé des dépenses CASH pour le coach IA
    cash_summary_payload = None
    if cash_expenses:
        from collections import Counter, defaultdict

        # total cash du mois
        total_cash_month = sum(
            Decimal(str(ce.amount)) for ce in cash_expenses if ce.amount and ce.amount > 0
        )

        # part du cash dans les dépenses totales
        if total_spent > 0:
            cash_share_of_spent = float((total_cash_month / total_spent) * Decimal("100"))
        else:
            cash_share_of_spent = 0.0

        # moyenne par jour avec du cash
        cash_by_day = defaultdict(Decimal)
        for ce in cash_expenses:
            if ce.amount and ce.amount > 0:
                cash_by_day[ce.expense_date] += Decimal(str(ce.amount))

        nb_days_with_cash = len(cash_by_day)
        if nb_days_with_cash > 0:
            avg_cash_per_day = float(total_cash_month / nb_days_with_cash)
        else:
            avg_cash_per_day = 0.0

        # nombre de "gros" jours cash (ex seuil 50€)
        HEAVY_THRESHOLD = Decimal("50")
        heavy_cash_days = sum(
            1 for _day, amount in cash_by_day.items() if amount >= HEAVY_THRESHOLD
        )

        # catégorie principale de cash
        cat_counter = Counter()
        for ce in cash_expenses:
            if ce.amount and ce.amount > 0:
                cat = ce.category_key or "cash_misc"
                cat_counter[cat] += Decimal(str(ce.amount))

        top_cash_category = None
        if cat_counter:
            top_cash_category = cat_counter.most_common(1)[0][0]

        # 👉 On prépare un dict que Pydantic convertira en CashSummary
        cash_summary_payload = {
            "total_cash_month": float(total_cash_month),
            "cash_share_of_spent": float(cash_share_of_spent),
            "avg_cash_per_day": float(avg_cash_per_day),
            "heavy_cash_days": int(heavy_cash_days),
            "top_cash_category": top_cash_category,
        }

    return BudgetAnalysis(
        budget_id=budget.id,
        year=budget.year,
        month=budget.month,
        currency=budget.currency,
        total_planned=float(total_planned),
        total_spent=float(total_spent),
        total_delta=float(total_delta),
        status=global_status,
        envelopes=envelope_analyses,
        suggestions=suggestions,
        cash_summary=cash_summary_payload,  # ✅ dict ou None
    )