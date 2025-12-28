from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

# --- Ajouter le chemin du projet pour pouvoir importer app.XXX ---
BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

# Maintenant on peut importer nos modules
from app.core.config import get_settings
from app.db.base import Base  # contient tous les modèles (User, etc.)
import app.models  # noqa: F401  # importe User et les futurs modèles

# Cette ligne lit le fichier alembic.ini
config = context.config

# Récupère les settings de l’app (DATABASE_URL vient du .env)
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

# Configure le logging (optionnel mais utile)
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# C’est ici qu’Alembic trouve les métadonnées des modèles
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()