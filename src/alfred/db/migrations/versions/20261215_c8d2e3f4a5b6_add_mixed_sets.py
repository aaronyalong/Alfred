"""Add mixed sets: a question can be a copy of another, so their answers are one history

Revision ID: c8d2e3f4a5b6
Revises: b7c1d2e3f4a5
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8d2e3f4a5b6"
down_revision: str | None = "b7c1d2e3f4a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Batch mode, so SQLite (the tests' default) can add and drop a foreign key too; Postgres
# gets plain ALTER TABLE statements.


def upgrade() -> None:
    with op.batch_alter_table("questions") as batch:
        batch.add_column(sa.Column("source_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "questions_source_id_fkey", "questions", ["source_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    # The older code doesn't know the mix origin, so mixed sets go, with their answers.
    op.execute("DELETE FROM practice_sets WHERE origin = 'mix'")
    with op.batch_alter_table("questions") as batch:
        batch.drop_constraint("questions_source_id_fkey", type_="foreignkey")
        batch.drop_column("source_id")
