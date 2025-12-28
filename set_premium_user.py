# scripts/set_premium_user.py

from app.db.session import SessionLocal
from app.models.user import User


def set_user_premium(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            print(f"❌ Aucun utilisateur trouvé avec l'email {email}")
            return

        user.is_premium = True
        db.commit()
        print(f"✅ L'utilisateur {email} est maintenant PREMIUM (is_premium = True)")
    finally:
        db.close()


if __name__ == "__main__":
    # 🔁 Mets ici l'email de ton user de test
    test_email = "hichem.boussouar@gmail.com"
    set_user_premium(test_email)