# app/crud/coach.py
from typing import List
from sqlalchemy.orm import Session

from app.models.coach_message import CoachMessage


def get_last_messages_for_user(
    db: Session,
    user_id: int,
    limit: int = 50,
) -> List[CoachMessage]:
    return (
        db.query(CoachMessage)
        .filter(CoachMessage.user_id == user_id)
        .order_by(CoachMessage.created_at.desc())
        .limit(limit)
        .all()
    )


def create_message(
    db: Session,
    *,
    user_id: int,
    role: str,
    content: str,
    type: str | None = None,
) -> CoachMessage:
    msg = CoachMessage(
        user_id=user_id,
        role=role,
        content=content,
        type=type,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg