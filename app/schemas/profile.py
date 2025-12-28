from pydantic import BaseModel
from typing import Optional


class UserProfileBase(BaseModel):
    risk_level: Optional[str] = None
    main_goal: Optional[str] = None
    saving_rate_target: Optional[float] = None
    has_emergency_fund: Optional[bool] = None


class UserProfileCreate(UserProfileBase):
    pass


class UserProfileRead(UserProfileBase):
    id: int
    user_id: int

    class Config:
        from_attributes = True


class UserProfileUpdate(UserProfileBase):
    """
    Utilisé pour créer / mettre à jour le profil.
    Tous les champs sont optionnels sauf has_emergency_fund
    (pour avoir une valeur par défaut).
    """
    pass