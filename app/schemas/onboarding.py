from pydantic import BaseModel
from typing import List, Literal, Optional


QuestionType = Literal["single_choice", "number", "boolean", "text"]


class OnboardingQuestion(BaseModel):
    id: str
    label: str
    type: QuestionType
    options: Optional[List[str]] = None  # pour single_choice


class OnboardingAnswers(BaseModel):
    answers: dict  # {"risk_level": "prudent", "main_goal": "epargne", ...}