"""leitner state, entitlements, reports

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-07 21:39:29.036901

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "entitlements",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("resource_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source IN ('points', 'purchase', 'promo')", name=op.f("ck_entitlements_source_valid")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_entitlements_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_entitlements")),
        sa.UniqueConstraint(
            "user_id", "resource_type", "resource_id", name=op.f("uq_entitlements_user_id")
        ),
    )
    op.create_table(
        "question_reports",
        sa.Column("question_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("reason", sa.String(length=16), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="open", nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "reason IN ('wrong_answer', 'unclear', 'outdated', 'typo', 'other')",
            name=op.f("ck_question_reports_reason_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'resolved', 'dismissed')",
            name=op.f("ck_question_reports_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name=op.f("fk_question_reports_question_id_questions"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_question_reports_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_question_reports")),
    )
    op.create_index(
        op.f("ix_question_reports_question_id"), "question_reports", ["question_id"], unique=False
    )
    op.create_index(
        "ix_question_reports_status", "question_reports", ["status", "created_at"], unique=False
    )
    op.create_index(
        "uq_question_reports_one_open",
        "question_reports",
        ["user_id", "question_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_table(
        "user_question_state",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("question_id", sa.UUID(), nullable=False),
        sa.Column("box", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("box BETWEEN 1 AND 5", name=op.f("ck_user_question_state_box_range")),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name=op.f("fk_user_question_state_question_id_questions"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_question_state_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_question_state")),
        sa.UniqueConstraint("user_id", "question_id", name=op.f("uq_user_question_state_user_id")),
    )
    op.create_index(
        "ix_user_question_state_due", "user_question_state", ["user_id", "due_at"], unique=False
    )
    op.add_column("categories", sa.Column("unlock_points", sa.Integer(), nullable=True))
    # Autogenerate does not see CHECK changes: allow the new 'review' mode by hand.
    op.drop_constraint(op.f("ck_game_sessions_mode_valid"), "game_sessions", type_="check")
    op.create_check_constraint(
        "mode_valid", "game_sessions", "mode IN ('learning', 'ladder', 'review')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Review games cannot exist under the old constraint, so remove them first.
    op.execute(
        "DELETE FROM game_answers WHERE session_id IN "
        "(SELECT id FROM game_sessions WHERE mode = 'review')"
    )
    op.execute("DELETE FROM game_sessions WHERE mode = 'review'")
    op.drop_constraint(op.f("ck_game_sessions_mode_valid"), "game_sessions", type_="check")
    op.create_check_constraint("mode_valid", "game_sessions", "mode IN ('learning', 'ladder')")
    op.drop_column("categories", "unlock_points")
    op.drop_index("ix_user_question_state_due", table_name="user_question_state")
    op.drop_table("user_question_state")
    op.drop_index(
        "uq_question_reports_one_open",
        table_name="question_reports",
        postgresql_where=sa.text("status = 'open'"),
    )
    op.drop_index("ix_question_reports_status", table_name="question_reports")
    op.drop_index(op.f("ix_question_reports_question_id"), table_name="question_reports")
    op.drop_table("question_reports")
    op.drop_table("entitlements")
