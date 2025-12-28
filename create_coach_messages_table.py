# scripts/create_coach_messages_table.py
from app.db.session import engine
from app.db.base import Base

# ⚠️ important : on importe le modèle pour qu'il soit enregistré dans Base.metadata
from app.models.coach_message import CoachMessage  # noqa: F401


def main():
    print("Creating coach_messages table...")
    Base.metadata.create_all(bind=engine, tables=[CoachMessage.__table__])
    print("Done.")


if __name__ == "__main__":
    main()