from __future__ import annotations
import logging
from datetime import datetime, timezone, date

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import Notification, Budget
from app.models.user import User
from app.crud.budget import list_budgets_for_user
from app.services.analysis import analyze_budget_for_month
from app.services.coach import generate_coach_message
from app.crud.notification import create_notification

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


def run_daily_budget_coach_notifications() -> None:
    """
    Job planifié :

    - Parcourt tous les users
    - Pour chacun, prend UNIQUEMENT le dernier budget réel (pas de budget futur)
      → typiquement le budget du mois courant ou, à défaut, le dernier mois passé.
    - Analyse ce budget et crée au max 1 notification 'budget_coach' par jour
      si le budget est en dépassement ou proche de la limite.
    """

    db: Session = SessionLocal()
    try:
        users = db.query(User).all()
        if not users:
            return

        # début de la journée (UTC) → évite de dupliquer la notif le même jour
        today_start = datetime.combine(date.today(), datetime.min.time()).replace(
            tzinfo=timezone.utc
        )

        now = datetime.now(timezone.utc)
        current_year = now.year
        current_month = now.month

        for user in users:
            # 🔹 1) Sélection du DERNIER budget réel (on exclut les mois futurs)
            budget = (
                db.query(Budget)
                .filter(
                    Budget.user_id == user.id,
                    # pas de budgets dans le futur
                    (Budget.year < current_year)
                    | ((Budget.year == current_year) & (Budget.month <= current_month)),
                )
                .order_by(Budget.year.desc(), Budget.month.desc(), Budget.id.desc())
                .first()
            )

            if not budget:
                continue

            # 🔹 2) Analyse de ce budget
            analysis = analyze_budget_for_month(
                db=db,
                user_id=user.id,
                budget=budget,
            )

            has_over = any(e.status == "over" for e in analysis.envelopes)
            has_warning = any(e.status == "warning" for e in analysis.envelopes)

            # si tout est vert → pas de notif
            if analysis.status == "ok" and not (has_over or has_warning):
                continue

            # 🔹 3) Vérifier si on n’a PAS déjà créé une notif aujourd’hui
            existing = (
                db.query(Notification)
                .filter(
                    Notification.user_id == user.id,
                    Notification.budget_id == budget.id,
                    Notification.type == "budget_coach",
                    Notification.created_at >= today_start,
                )
                .first()
            )

            if existing:
                # une notif pour CE budget a déjà été créée aujourd’hui → on skip
                continue

            # 🔹 4) Générer le message IA pour CE budget
            coach_text = generate_coach_message(analysis)
            if not coach_text:
                continue

            title = "Alerte budget" if has_over else "Surveille ton budget"

            notif = Notification(
                user_id=user.id,
                type="budget_coach",
                title=title,
                body=coach_text,
                budget_id=budget.id,
            )
            db.add(notif)

        db.commit()

    finally:
        db.close()