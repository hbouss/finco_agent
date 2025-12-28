# scripts/create_user_profile_table.py

from app.db.session import engine
from app.db.base import Base

# 👇 IMPORT *OBLIGATOIRE* pour que le modèle soit enregistré dans Base.metadata
from app.models import user_profile  # noqa: F401


def main():
    print("🔧 Création des tables manquantes (dont user_profiles)...")
    Base.metadata.create_all(bind=engine)
    print("✅ Terminé.")


if __name__ == "__main__":
    main()