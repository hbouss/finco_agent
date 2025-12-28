from sqlalchemy.orm import Session
from typing import Optional

from app.models.user_profile import UserProfile
from app.schemas.profile import UserProfileUpdate


def get_profile_by_user_id(db: Session, user_id: int) -> Optional[UserProfile]:
    return (
        db.query(UserProfile)
        .filter(UserProfile.user_id == user_id)
        .first()
    )


def upsert_profile_for_user(
    db: Session,
    *,
    user_id: int,
    data: UserProfileUpdate,
) -> UserProfile:
    profile = get_profile_by_user_id(db, user_id=user_id)

    if profile is None:
        profile = UserProfile(
            user_id=user_id,
            risk_level=data.risk_level,
            main_goal=data.main_goal,
            saving_rate_target=data.saving_rate_target,
            has_emergency_fund=data.has_emergency_fund,
        )
        db.add(profile)
    else:
        profile.risk_level = data.risk_level
        profile.main_goal = data.main_goal
        profile.saving_rate_target = data.saving_rate_target
        profile.has_emergency_fund = data.has_emergency_fund

    db.commit()
    db.refresh(profile)
    return profile