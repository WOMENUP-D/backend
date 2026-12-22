"""What she says about the skills a profession asks for.

One row per skill she has marked, keyed by the skill's slug in
`data/professions.json`. The slug is shared across professions, so SQL marked
on one is marked on every other. Her own word, not evidence: it lives apart
from `user_skills`, whose statuses the platform derives from records.
"""

from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SkillStanding
from app.models.base import Base, TimestampMixin, UUIDMixin, str_enum


class ProfessionSkillMark(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "profession_skill_marks"
    __table_args__ = (
        UniqueConstraint("user_id", "skill_slug", name="uq_profession_skill_marks_user_skill"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    skill_slug: Mapped[str] = mapped_column(String(80), nullable=False)
    standing: Mapped[SkillStanding] = mapped_column(str_enum(SkillStanding, 20), nullable=False)
