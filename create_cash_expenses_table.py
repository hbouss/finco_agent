# scripts/create_cash_expenses_table.py
from app.db.session import engine
from app.db.base import Base
from app.models import cash  # noqa: F401  (important pour registrer le modèle)

def main():
    print("Création de la table cash_expenses si elle n'existe pas…")
    Base.metadata.create_all(bind=engine, tables=[cash.CashExpense.__table__])
    print("OK.")

if __name__ == "__main__":
    main()