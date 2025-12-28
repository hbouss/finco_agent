"""add provider tokens + sync lock to bank_connections

Revision ID: ca31160f89a6
Revises: 293399ceda25
Create Date: 2025-12-19 22:54:52.586942

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ca31160f89a6'
down_revision: Union[str, Sequence[str], None] = '293399ceda25'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("bank_connections", sa.Column("provider_access_token", sa.String(length=2048), nullable=True))
    op.add_column("bank_connections", sa.Column("provider_refresh_token", sa.String(length=2048), nullable=True))
    op.add_column("bank_connections", sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("bank_connections", sa.Column("sync_in_progress", sa.Boolean(), nullable=False, server_default=sa.text("0")))
    op.add_column("bank_connections", sa.Column("last_sync_started_at", sa.DateTime(timezone=True), nullable=True))

    # Optionnel : enlever le default après (SQLite s’en fiche souvent)
    # op.alter_column("bank_connections", "sync_in_progress", server_default=None)


def downgrade():
    op.drop_column("bank_connections", "last_sync_started_at")
    op.drop_column("bank_connections", "sync_in_progress")

    op.drop_column("bank_connections", "token_expires_at")
    op.drop_column("bank_connections", "provider_refresh_token")
    op.drop_column("bank_connections", "provider_access_token")