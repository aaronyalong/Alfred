"""Rename courses to spaces, with a kind

A course becomes one kind of study space; "About you" (kind personal) is the next. Renamed in
place, so existing courses and everything in them are kept, with kind course.

Plain ALTER statements, which Postgres and SQLite (3.35 and later) both understand: Alembic's
alter_column and drop_column need batch mode on SQLite, which copies whole tables.

Revision ID: ad3593494361
Revises: 13b961f896c3
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad3593494361"
down_revision: str | None = "13b961f896c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The tables whose rows belong to a course, now to a space.
_OWNED = ("documents", "practice_sets")


def upgrade() -> None:
    op.rename_table("courses", "spaces")
    op.add_column(
        "spaces",
        sa.Column("kind", sa.String(length=20), nullable=False, server_default="course"),
    )
    for table in _OWNED:
        _rename_owner(table, "course_id", "space_id")


def downgrade() -> None:
    # Spaces of other kinds stay, as courses: nothing in them is lost.
    for table in _OWNED:
        _rename_owner(table, "space_id", "course_id")
    op.execute("ALTER TABLE spaces DROP COLUMN kind")
    op.rename_table("spaces", "courses")


def _rename_owner(table: str, old: str, new: str) -> None:
    op.drop_index(f"ix_{table}_{old}", table_name=table)
    op.execute(f"ALTER TABLE {table} RENAME COLUMN {old} TO {new}")
    op.create_index(f"ix_{table}_{new}", table, [new])
