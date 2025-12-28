from datetime import datetime, timezone
from typing import List

from sqlalchemy.orm import Session

from app.models.notification import Notification


def create_notification(
    db: Session,
    *,
    user_id: int,
    budget_id: int | None,
    type: str,
    title: str,
    body: str,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        budget_id=budget_id,
        type=type,
        title=title,
        body=body,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


def list_notifications_for_user(
    db: Session,
    *,
    user_id: int,
    unread_only: bool = False,
) -> List[Notification]:
    query = db.query(Notification).filter(Notification.user_id == user_id)
    if unread_only:
        query = query.filter(Notification.read == False)  # noqa: E712
    return query.order_by(Notification.created_at.desc()).all()


def mark_notification_as_read(
    db: Session,
    *,
    notification: Notification,
) -> Notification:
    if not notification.read:
        notification.read = True
        notification.read_at = datetime.now(timezone.utc)
        db.add(notification)
        db.commit()
        db.refresh(notification)
    return notification