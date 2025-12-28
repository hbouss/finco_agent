from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings
from pydantic import AnyUrl, Field


class Settings(BaseSettings):
    # Nom du projet
    PROJECT_NAME: str = "FinCo Agent"

    # URL BDD (on mettra une vraie valeur dans .env)
    DATABASE_URL: str = "postgresql+psycopg2://user:password@localhost:5432/finco_agent"

    # JWT
    JWT_SECRET_KEY: str = "CHANGE_ME_IN_ENV"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24h

    # OpenAI / autre LLM (placeholder)
    OPENAI_API_KEY: str | None = None
    bank_provider: str = "tink"
    TINK_CLIENT_ID: str | None = None
    TINK_CLIENT_SECRET: str | None = None
    TINK_REDIRECT_URI: str | None = None
    TINK_ENVIRONMENT: str = "sandbox"  # sandbox / production
    TINK_MARKET: str = "FR"
    TINK_LOCALE: str = "fr_FR"
    TINK_WEBHOOK_SECRET: Optional[str] = None
    finnhub_api_key: str | None = Field(
        default=None,
        env="FINNHUB_API_KEY",  # 👈 lit la variable d'env FINNHUB_API_KEY
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()