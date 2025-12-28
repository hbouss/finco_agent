# app/schemas/coach.py
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel

from app.schemas.analysis import BudgetAnalysis


# 🔹 Ton schéma existant (on le garde)
class CoachResponse(BaseModel):
    analysis: BudgetAnalysis
    coach_message: str


# 🔹 Nouveaux schémas pour le mode "chat"

class CoachMessageBase(BaseModel):
    role: str            # "user" ou "coach"
    content: str
    type: Optional[str] = None  # ex: "user_chat", "coach_reply", "cash_question", ...


class CoachMessageCreate(BaseModel):
    # payload quand l’utilisateur envoie un message
    content: str


class CoachMessageRead(CoachMessageBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True  # pour .from_orm / SQLAlchemy


class CoachConversation(BaseModel):
    messages: List[CoachMessageRead]