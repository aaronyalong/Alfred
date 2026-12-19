"""Add follow-up questions to interview responses

Existing responses had none: depth 0 and an empty list.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f6a7b8c9d0e1"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("responses", sa.Column("depth", sa.Integer(), nullable=False, server_default="0"))
    op.add_column(
        "responses",
        sa.Column(
            "follow_ups",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
            server_default="[]",
        ),
    )


def downgrade() -> None:
    # The follow-ups and their answers are lost; each response keeps its first answer.
    op.execute("ALTER TABLE responses DROP COLUMN follow_ups")
    op.execute("ALTER TABLE responses DROP COLUMN depth")
