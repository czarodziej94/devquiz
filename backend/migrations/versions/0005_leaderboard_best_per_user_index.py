"""leaderboard best-per-user index

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-06 22:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_WHERE = sa.text("mode = 'ladder' AND status = 'finished' AND score > 0")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "ix_game_sessions_best_per_user",
        "game_sessions",
        ["user_id", sa.text("score DESC"), "finished_at"],
        postgresql_where=_WHERE,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_game_sessions_best_per_user", table_name="game_sessions", postgresql_where=_WHERE
    )
