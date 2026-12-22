"""Her marks on the skills a profession asks for: known, learning, missing.

One row per user and skill, deleted with the user (ON DELETE CASCADE). See
app/models/profession.py.

Additive. Downgrade drops the table and the marks in it.

Revision ID: 0043
Revises: 0042
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profession_skill_marks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("skill_slug", sa.String(80), nullable=False),
        sa.Column(
            "standing",
            sa.Enum(
                "known",
                "learning",
                "missing",
                name="skillstanding",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("user_id", "skill_slug", name="uq_profession_skill_marks_user_skill"),
    )


def downgrade() -> None:
    op.drop_table("profession_skill_marks")
