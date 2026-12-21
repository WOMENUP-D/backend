"""Professions: ten jobs, what each asks for and which courses teach it.

Open to visitors, like the course catalogue it points into. Signed in, the same
answers also say where the caller stands; there is no route that takes a user id.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUserDep, DbSession, OptionalUserDep
from app.schemas.profession import ProfessionDetail, ProfessionRead, SkillMarkIn
from app.services import professions

router = APIRouter(prefix="/professions", tags=["professions"])


@router.get("", response_model=list[ProfessionRead])
async def list_professions(session: DbSession, user: OptionalUserDep) -> list[ProfessionRead]:
    return await professions.catalogue(session, uuid.UUID(user.id) if user else None)


@router.put("/skills/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def mark_skill(
    slug: str, payload: SkillMarkIn, user: CurrentUserDep, session: DbSession
) -> None:
    """Say where she stands on a skill. It holds on every profession asking for it."""
    if not professions.names_skill(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found")
    await professions.mark(
        session, user_id=uuid.UUID(user.id), slug=slug, standing=payload.standing
    )


@router.get("/{slug}", response_model=ProfessionDetail)
async def read_profession(slug: str, session: DbSession, user: OptionalUserDep) -> ProfessionDetail:
    item = professions.by_slug(slug)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profession not found")
    return await professions.detail(session, item, uuid.UUID(user.id) if user else None)
