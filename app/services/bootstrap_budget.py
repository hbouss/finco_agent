# app/services/bootstrap_budget.py
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.user_profile import UserProfile
from app.models.budget import Budget, Envelope
from app.models.banking import Transaction


def _get_or_create_monthly_budget(
    db: Session,
    user_id: int,
    year: int,
    month: int,
) -> Budget:
    """Renvoie le budget du mois (year/month) pour ce user, ou le crée s'il n'existe pas."""
    existing = (
        db.query(Budget)
        .filter(
            Budget.user_id == user_id,
            Budget.year == year,
            Budget.month == month,
        )
        .first()
    )
    if existing:
        return existing

    budget = Budget(
        user_id=user_id,
        year=year,
        month=month,
        currency="EUR",
        # planned_income sera mis un peu plus bas
    )
    db.add(budget)
    db.flush()  # pour avoir budget.id

    return budget


def _estimate_monthly_income(db: Session, user_id: int) -> Decimal:
    """
    Estime le revenu mensuel à partir des transactions bancaires Tink.

    - 90 derniers jours
    - uniquement les montants POSITIFS (crédits)
    - moyenne mensuelle = total / 3
    """
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=90)

    txs = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.booking_date >= start,
            Transaction.is_deleted == False,  # noqa: E712
            Transaction.amount > 0,           # 👉 uniquement les crédits
        )
        .all()
    )

    total_income = Decimal("0")
    for tx in txs:
        if tx.amount and tx.amount > 0:
            total_income += Decimal(str(tx.amount))

    if total_income > 0:
        monthly = total_income / Decimal("3")
        return monthly.quantize(Decimal("0.01"))

    # Fallback si aucune transaction de revenu trouvée
    return Decimal("1000.00")


def _create_or_update_envelopes(
    db: Session,
    user_id: int,
    budget: Budget,
    monthly_income: Decimal,
) -> None:
    """
    Crée ou MET À JOUR les enveloppes “starter”.

    👉 IMPORTANT : si les enveloppes existent déjà, on met à jour leur planned_amount
    en fonction du nouveau monthly_income (donc ça reflète bien Tink).
    """

    presets = [
        ("Loyer / Crédit logement", "housing", Decimal("0.32")),
        ("Charges fixes & abonnements", "fixed_charges", Decimal("0.07")),
        ("Courses (supermarché)", "groceries", Decimal("0.20")),
        ("Repas extérieurs / restaurants", "food_outside", Decimal("0.05")),
        ("Transports (carburant, train…)", "transport", Decimal("0.07")),

        ("Santé & assurances", "health", Decimal("0.05")),
        ("Famille & enfants", "family_kids", Decimal("0.05")),
        ("Shopping / vêtements", "shopping", Decimal("0.04")),
        ("Sorties & loisirs", "leisure", Decimal("0.04")),
        ("Voyages & week-ends", "travel", Decimal("0.03")),

        ("Épargne projets", "savings_goals", Decimal("0.04")),
        ("Fonds d’urgence", "emergency_fund", Decimal("0.02")),

        ("Autres / imprévus", "other_unknown", Decimal("0.02")),
    ]

    for label, cat_key, ratio in presets:
        planned = monthly_income * ratio

        existing = (
            db.query(Envelope)
            .filter(
                Envelope.user_id == user_id,
                Envelope.budget_id == budget.id,
                Envelope.category_key == cat_key,
            )
            .first()
        )

        if existing:
            # 🔁 On met à jour le montant prévu pour refléter le nouveau revenu
            existing.name = label  # au cas où le libellé ait changé
            existing.planned_amount = float(planned)
            db.add(existing)
        else:
            env = Envelope(
                user_id=user_id,
                budget_id=budget.id,
                name=label,
                category_key=cat_key,
                planned_amount=float(planned),
                spent_amount=0.0,
            )
            db.add(env)


def bootstrap_budget_for_user(db: Session, user_id: int) -> Budget:
    """
    - Crée / récupère le budget du mois courant
    - Estime le revenu mensuel via Tink
    - Met à jour planned_income + enveloppes starter (création ou update)
    """
    now = datetime.now(tz=timezone.utc)
    year, month = now.year, now.month

    profile = (
        db.query(UserProfile)
        .filter(UserProfile.user_id == user_id)
        .first()
    )
    # Ici on n'oblige pas le profil, mais tu peux le rendre obligatoire si tu veux

    # 1) Budget du mois (idempotent)
    budget = _get_or_create_monthly_budget(db, user_id=user_id, year=year, month=month)

    # 2) Revenu mensuel estimé à partir des transactions Tink
    monthly_income = _estimate_monthly_income(db, user_id=user_id)

    # 🧮 On stocke aussi ce revenu dans le budget, si ton modèle a ce champ
    if hasattr(budget, "planned_income"):
        budget.planned_income = float(monthly_income)
        db.add(budget)

    # 3) Enveloppes starter : création OU mise à jour des montants prévus
    _create_or_update_envelopes(
        db=db,
        user_id=user_id,
        budget=budget,
        monthly_income=monthly_income,
    )

    db.commit()
    db.refresh(budget)
    return budget