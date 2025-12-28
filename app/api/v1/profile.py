from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.user import UserRead
from app.schemas.profile import UserProfileRead, UserProfileUpdate
from app.crud.profile import get_profile_by_user_id, upsert_profile_for_user

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("/", response_model=UserProfileRead)
def get_my_profile(
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    profile = get_profile_by_user_id(db, user_id=current_user.id)
    if not profile:
        # on renvoie un 404 si le profil n'existe pas encore
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profil financier non encore complété.",
        )
    return profile


@router.put("/", response_model=UserProfileRead)
def update_my_profile(
    payload: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: UserRead = Depends(get_current_user),
):
    profile = upsert_profile_for_user(
        db,
        user_id=current_user.id,
        data=payload,
    )
    return profile