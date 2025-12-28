# app/models/coach_message.py
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base import Base


class CoachMessage(Base):
    __tablename__ = "coach_messages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)

    # "user" | "coach" (on garde simple pour l’instant)
    role = Column(String, nullable=False)

    # message texte
    content = Column(Text, nullable=False)

    # type de message (optionnel) : "general", "cash_question", "challenge", etc.
    type = Column(String, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="coach_messages")