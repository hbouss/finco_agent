# app/dependencies/auth.py

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.user import TokenPayload, UserRead
from app.db.session import get_db
from app.crud.user import get_user_by_id

settings = get_settings()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> UserRead:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Impossible de valider les identifiants.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        token_data = TokenPayload(**payload)
    except JWTError:
        raise credentials_exception

    if token_data.sub is None:
        raise credentials_exception

    user = get_user_by_id(db, int(token_data.sub))
    if not user:
        raise credentials_exception

    # 👉 renvoie un Pydantic UserRead avec is_premium dedans
    return UserRead.model_validate(user)


# 👇 Dépendance spéciale "Premium only" (au niveau module, PAS dans la fonction)
def require_premium_user(
    current_user: UserRead = Depends(get_current_user),
) -> UserRead:
    if not current_user.is_premium:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="FinCo Premium requis pour accéder à cette fonctionnalité.",
        )
    return current_user