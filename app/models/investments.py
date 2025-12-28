# app/models/investments.py

from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    DateTime,
    ForeignKey,
    Float,
)

# ⬇️ ADAPTE CET IMPORT pour qu'il soit IDENTIQUE à tes autres modèles
# ex : si dans budget.py tu as "from app.db.base_class import Base",
#      utilise exactement la même chose ici.
from app.db.base import Base


class Investment(Base):
    __tablename__ = "investments"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Instrument
    symbol = Column(String(50), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    currency = Column(String(10), nullable=False, default="EUR")

    # Montants
    amount_invested = Column(Numeric(12, 2), nullable=False)
    quantity = Column(Float, nullable=False)
    avg_buy_price = Column(Numeric(12, 4), nullable=False)

    # Métadonnées
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )