"""Profession contracts: the short list, and one profession skill by skill."""

from __future__ import annotations

from pydantic import BaseModel

from app.core.constants import SkillStanding
from app.schemas.opportunity import ProgramBrief


class SkillMarkIn(BaseModel):
    standing: SkillStanding


class SalarySource(BaseModel):
    name: str
    url: str
    year: int


class SalaryHint(BaseModel):
    """What the work pays a month, in millions of soum, as a named source
    published it: a range, a floor, or a typical figure. Never our estimate."""

    low: int | None = None
    high: int | None = None
    typical: int | None = None
    source: SalarySource


class ProfessionFit(BaseModel):
    """Her core skills on a profession. Absent for a visitor."""

    known: int
    total: int


class ProfessionRead(BaseModel):
    """A profession as the list shows it."""

    slug: str
    title_i18n: dict
    summary_i18n: dict
    salary: SalaryHint
    #: Core skills only, in learning order.
    skills: list[dict] = []
    course_count: int = 0
    fit: ProfessionFit | None = None


class ProfessionSkillRead(BaseModel):
    """One skill the work asks for and the courses that teach it, first step
    first. No courses means the catalogue has none yet, and the page says so."""

    slug: str
    name_i18n: dict
    #: Asked for in most listings, or a plus.
    core: bool
    note_i18n: dict | None = None
    #: None for a visitor: there is nobody to have a standing.
    standing: SkillStanding | None = None
    courses: list[ProgramBrief] = []


class ProfessionDetail(BaseModel):
    slug: str
    title_i18n: dict
    summary_i18n: dict
    salary: SalaryHint
    #: What to search the job board for.
    vacancy_query: str
    skills: list[ProfessionSkillRead] = []
    course_count: int = 0
    fit: ProfessionFit | None = None
