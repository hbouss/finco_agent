from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.onboarding import OnboardingQuestion, OnboardingAnswers
from app.schemas.profile import UserProfileRead
from app.models.user_profile import UserProfile

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("/questions", response_model=list[OnboardingQuestion])
def get_onboarding_questions(
    current_user: UserRead = Depends(get_current_user),
):
    """
    Renvoie une petite liste de questions standardisées pour le questionnaire IA.
    (On peut les rendre dynamiques plus tard.)
    """
    return [
        OnboardingQuestion(
            id="risk_level",
            label="Quel est ton niveau de confort avec le risque sur tes finances ?",
            type="single_choice",
            options=["prudent", "equilibre", "dynamique"],
        ),
        OnboardingQuestion(
            id="main_goal",
            label="Ton objectif principal pour les 12 prochains mois ?",
            type="single_choice",
            options=["sortir_decouvert", "epargne", "investissement", "projet"],
        ),
        OnboardingQuestion(
            id="saving_rate_target",
            label="Combien % de ton revenu mensuel aimerais-tu épargner ?",
            type="number",
        ),
        OnboardingQuestion(
            id="has_emergency_fund",
            label="As-tu déjà une épargne de secours (3 à 6 mois de dépenses) ?",
            type="boolean",
        ),
    ]


@router.post("/answers", response_model=UserProfileRead)
def submit_onboarding_answers(
    payload: OnboardingAnswers,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    """
    Reçoit les réponses, crée ou met à jour le profil utilisateur,
    et plus tard pourra lancer la création automatique du budget/enveloppes.
    """
    answers = payload.answers

    profile = (
        db.query(UserProfile)
        .filter(UserProfile.user_id == current_user.id)
        .first()
    )

    if not profile:
        profile = UserProfile(user_id=current_user.id)

    profile.risk_level = answers.get("risk_level")
    profile.main_goal = answers.get("main_goal")

    saving_rate = answers.get("saving_rate_target")
    profile.saving_rate_target = float(saving_rate) if saving_rate is not None else None

    has_ef = answers.get("has_emergency_fund")
    if isinstance(has_ef, bool):
        profile.has_emergency_fund = has_ef
    elif isinstance(has_ef, str):
        profile.has_emergency_fund = has_ef.lower() in ["true", "1", "oui", "yes"]

    db.add(profile)
    db.commit()
    db.refresh(profile)

    return profile