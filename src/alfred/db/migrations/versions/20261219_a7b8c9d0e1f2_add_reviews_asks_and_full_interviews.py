"""Add code reviews, questions to Alfred and full interviews

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("code_submissions", sa.Column("review_status", sa.String(length=20)))
    op.add_column("code_submissions", sa.Column("review", _JSON))
    op.add_column("code_submissions", sa.Column("review_error", sa.Text()))
    op.add_column("code_submissions", sa.Column("review_cost_usd", sa.Double()))
    op.create_table(
        "asks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("answer", _JSON),
        sa.Column("cost_usd", sa.Double()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["question_id"], ["questions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_asks_question_id", "asks", ["question_id"])
    op.create_table(
        "full_interviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("parts", _JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("full_interviews")
    op.drop_table("asks")
    for column in ("review_cost_usd", "review_error", "review", "review_status"):
        op.drop_column("code_submissions", column)
