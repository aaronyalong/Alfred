"""Add the origin of practice sets: written by Claude on request, or from a question bank

Existing sets were all written by Claude, so they get origin generated.

Revision ID: b7c1d2e3f4a5
Revises: 713e765bb87d
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7c1d2e3f4a5"
down_revision: str | None = "713e765bb87d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "practice_sets",
        sa.Column("origin", sa.String(length=20), nullable=False, server_default="generated"),
    )


def downgrade() -> None:
    # Bank sets would read as Claude-written ones; reload the banks after upgrading again.
    op.execute("ALTER TABLE practice_sets DROP COLUMN origin")
