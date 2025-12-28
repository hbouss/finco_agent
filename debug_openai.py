# scripts/debug_openai.py
from app.core.config import get_settings

def main():
    settings = get_settings()
    print("OPENAI_API_KEY présent ? ", bool(settings.OPENAI_API_KEY))
    print("Valeur (tronquée) :", (settings.OPENAI_API_KEY or "")[:8] + "..." if settings.OPENAI_API_KEY else "None")

if __name__ == "__main__":
    main()