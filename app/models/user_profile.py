from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base import Base


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, index=True)

    # quelques champs simples pour commencer
    risk_level = Column(String, nullable=True)  # "prudent", "equilibre", "dynamique"
    main_goal = Column(String, nullable=True)   # "sortir_decouvert", "epargne", "investissement", ...
    saving_rate_target = Column(Float, nullable=True)  # ex : 0.15 = 15% du revenu
    has_emergency_fund = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    user = relationship("User", back_populates="profile")