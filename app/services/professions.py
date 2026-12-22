"""Professions: ten jobs, the skills they ask for, and the courses for each.

The list is written by hand in `data/professions.json` and ships with the
release: a pilot small enough that every course on it was chosen by a person
rather than ranked. The file names courses by slug; only the ones that are
published right now are shown, so a course taken down disappears from here
without an edit.

Her standing on a skill is what she says it is. These courses are taught on
partner sites, which report nothing back, so the platform cannot know that she
took one: she marks a skill known, learning or missing herself. Until she does,
a skill her profile already holds reads as known and the rest as missing.

A skill the taxonomy only knows as part of something broader ("Python" is an
alias of "programming") carries no `skill` in the file. Matching it on the
broader skill would tell a Java developer that she knows Python.

`data/` is read relative to the working directory, like the other content
files: in the image `__file__` points into site-packages.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import SkillStanding
from app.models.profession import ProfessionSkillMark
from app.models.program import Program
from app.schemas.profession import (
    ProfessionDetail,
    ProfessionFit,
    ProfessionRead,
    ProfessionSkillRead,
    SalaryHint,
)
from app.services import skills as skill_service
from app.services.vacancy_courses import program_brief

PROFESSIONS_FILE = Path("data/professions.json")


@dataclass(frozen=True)
class ProfessionSkill:
    slug: str
    name_i18n: dict[str, str]
    core: bool
    courses: tuple[str, ...]
    #: The taxonomy skill that means exactly this, when there is one.
    skill: str | None = None
    note_i18n: dict[str, str] | None = None


@dataclass(frozen=True)
class Profession:
    slug: str
    title_i18n: dict[str, str]
    summary_i18n: dict[str, str]
    vacancy_query: str
    salary: SalaryHint
    skills: tuple[ProfessionSkill, ...]


def parse(raw: dict) -> tuple[Profession, ...]:
    return tuple(
        Profession(
            slug=item["slug"],
            title_i18n=item["title"],
            summary_i18n=item["summary"],
            vacancy_query=item["query"],
            salary=SalaryHint.model_validate(item["salary"]),
            skills=tuple(
                ProfessionSkill(
                    slug=skill["slug"],
                    name_i18n=skill["name"],
                    core=skill["need"] == "core",
                    courses=tuple(skill["courses"]),
                    skill=skill.get("skill"),
                    note_i18n=skill.get("note"),
                )
                for skill in item["skills"]
            ),
        )
        for item in raw["professions"]
    )


@lru_cache(maxsize=1)
def load() -> tuple[Profession, ...]:
    return parse(json.loads(PROFESSIONS_FILE.read_text(encoding="utf-8")))


def by_slug(slug: str) -> Profession | None:
    return next((item for item in load() if item.slug == slug), None)


@dataclass(frozen=True)
class Standing:
    """What of hers bears on the list. Empty for somebody new."""

    marks: dict[str, SkillStanding]
    held: set[str]

    def on(self, skill: ProfessionSkill) -> SkillStanding:
        if (marked := self.marks.get(skill.slug)) is not None:
            return marked
        return SkillStanding.KNOWN if skill.skill in self.held else SkillStanding.MISSING


async def _standing(session: AsyncSession, user_id: uuid.UUID) -> Standing:
    rows = await session.execute(
        select(ProfessionSkillMark.skill_slug, ProfessionSkillMark.standing).where(
            ProfessionSkillMark.user_id == user_id
        )
    )
    return Standing(
        marks=dict(rows.tuples().all()),
        held=await skill_service.skill_keys(session, user_id),
    )


def names_skill(slug: str) -> bool:
    return any(skill.slug == slug for item in load() for skill in item.skills)


async def mark(
    session: AsyncSession, *, user_id: uuid.UUID, slug: str, standing: SkillStanding
) -> None:
    """Record what she says about a skill. One statement, so two quick taps
    cannot collide on the unique key."""
    await session.execute(
        insert(ProfessionSkillMark)
        .values(user_id=user_id, skill_slug=slug, standing=standing)
        .on_conflict_do_update(
            constraint="uq_profession_skill_marks_user_skill",
            set_={"standing": standing, "updated_at": func.now()},
        )
    )


async def _programs(
    session: AsyncSession, professions: tuple[Profession, ...]
) -> dict[str, Program]:
    slugs = {slug for item in professions for skill in item.skills for slug in skill.courses}
    rows = await session.execute(
        select(Program).where(Program.slug.in_(slugs), Program.is_published.is_(True))
    )
    return {program.slug: program for program in rows.scalars()}


def _courses(skill: ProfessionSkill, programs: dict[str, Program]) -> list[Program]:
    return [programs[slug] for slug in skill.courses if slug in programs]


def _count(item: Profession, programs: dict[str, Program]) -> int:
    return len({p.id for skill in item.skills for p in _courses(skill, programs)})


def _fit(item: Profession, standing: Standing | None) -> ProfessionFit | None:
    if standing is None:
        return None
    core = [skill for skill in item.skills if skill.core]
    known = sum(standing.on(skill) is SkillStanding.KNOWN for skill in core)
    return ProfessionFit(known=known, total=len(core))


async def catalogue(session: AsyncSession, user_id: uuid.UUID | None) -> list[ProfessionRead]:
    items = load()
    programs = await _programs(session, items)
    standing = await _standing(session, user_id) if user_id else None
    return [
        ProfessionRead(
            slug=item.slug,
            title_i18n=item.title_i18n,
            summary_i18n=item.summary_i18n,
            salary=item.salary,
            skills=[skill.name_i18n for skill in item.skills if skill.core],
            course_count=_count(item, programs),
            fit=_fit(item, standing),
        )
        for item in items
    ]


async def detail(
    session: AsyncSession, item: Profession, user_id: uuid.UUID | None
) -> ProfessionDetail:
    programs = await _programs(session, (item,))
    standing = await _standing(session, user_id) if user_id else None
    skills = []
    for skill in item.skills:
        courses = _courses(skill, programs)
        skills.append(
            ProfessionSkillRead(
                slug=skill.slug,
                name_i18n=skill.name_i18n,
                core=skill.core,
                note_i18n=skill.note_i18n,
                standing=standing.on(skill) if standing else None,
                courses=[program_brief(program) for program in courses],
            )
        )
    return ProfessionDetail(
        slug=item.slug,
        title_i18n=item.title_i18n,
        summary_i18n=item.summary_i18n,
        salary=item.salary,
        vacancy_query=item.vacancy_query,
        skills=skills,
        course_count=_count(item, programs),
        fit=_fit(item, standing),
    )
