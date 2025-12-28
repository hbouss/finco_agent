# app/scripts/create_coach_table.py
from app.db.session import engine
from app.models.coach_message import CoachMessage

def main():
    CoachMessage.__table__.create(bind=engine, checkfirst=True)
    print("✅ Table 'coach_messages' créée (ou déjà existante).")

if __name__ == "__main__":
    main()