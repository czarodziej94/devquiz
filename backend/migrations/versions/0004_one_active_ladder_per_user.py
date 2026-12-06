"""one active ladder per user

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06 21:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "uq_game_sessions_one_active_ladder",
        "game_sessions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("mode = 'ladder' AND status = 'active'"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "uq_game_sessions_one_active_ladder",
        table_name="game_sessions",
        postgresql_where=sa.text("mode = 'ladder' AND status = 'active'"),
    )
