"""add is_premium to users

Revision ID: 293399ceda25
Revises: 9e54f78defb3
Create Date: 2025-12-12 22:48:35.297430

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "293399ceda25"
down_revision: Union[str, Sequence[str], None] = "9e54f78defb3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    cols = [c["name"] for c in inspector.get_columns("users")]

    # ✅ On n'ajoute la colonne que si elle n'existe pas déjà
    if "is_premium" not in cols:
        op.add_column(
            "users",
            sa.Column(
                "is_premium",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )
        # (optionnel) retirer le server_default après coup
        op.alter_column("users", "is_premium", server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = [c["name"] for c in inspector.get_columns("users")]

    # On ne drop que si elle existe
    if "is_premium" in cols:
        op.drop_column("users", "is_premium")