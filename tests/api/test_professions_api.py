"""Professions over HTTP: open to visitors, and honest about where she stands."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select

from app.core.constants import (
    Language,
    ProgramCategory,
    SkillCategory,
    SkillStatus,
)
from app.models.profession import ProfessionSkillMark
from app.models.program import Program
from app.models.skill import Skill, UserSkill
from app.models.user import User
from app.services import retention

URL = "/api/v1/professions"
PYTHON = "stepik-58852"


async def _course(session, slug: str, *, published: bool = True) -> Program:
    program = Program(
        slug=slug,
        title_i18n={"ru": slug},
        goal_i18n={},
        description_i18n={},
        category=ProgramCategory.DIGITAL_SKILLS,
        language=Language.RU,
        learning_outcomes=[],
        skills_taught=[],
        is_published=published,
        published_at=datetime.now(UTC),
    )
    session.add(program)
    await session.flush()
    return program


async def _woman(session, user_id: uuid.UUID) -> None:
    session.add(User(id=user_id, phone="+998901112233", language=Language.UZ))
    await session.flush()


def _skill(body: dict, slug: str) -> dict:
    return next(skill for skill in body["skills"] if skill["slug"] == slug)


async def test_a_visitor_sees_the_list_and_no_personal_state(client, session):
    await _course(session, PYTHON)
    body = (await client.get(URL)).json()
    assert len(body) == 10
    python = next(item for item in body if item["slug"] == "python-developer")
    assert python["course_count"] == 1
    assert python["fit"] is None

    detail = (await client.get(f"{URL}/python-developer")).json()
    assert detail["fit"] is None
    assert all(skill["standing"] is None for skill in detail["skills"])
    assert [c["slug"] for c in _skill(detail, "python")["courses"]] == [PYTHON]


async def test_an_unpublished_course_is_not_offered(client, session):
    await _course(session, PYTHON, published=False)
    detail = (await client.get(f"{URL}/python-developer")).json()
    assert _skill(detail, "python")["courses"] == []
    assert detail["course_count"] == 0


async def _mark(client, headers, slug: str, standing: str) -> int:
    response = await client.put(
        f"{URL}/skills/{slug}", json={"standing": standing}, headers=headers
    )
    return response.status_code


async def test_her_mark_holds_on_every_profession(client, session, user_id, auth_headers):
    await _woman(session, user_id)
    assert await _mark(client, auth_headers, "sql", "learning") == 204
    assert await _mark(client, auth_headers, "sql", "known") == 204  # changed, not duplicated
    assert await _mark(client, auth_headers, "git", "learning") == 204

    for slug in ("python-developer", "java-developer"):
        detail = (await client.get(f"{URL}/{slug}", headers=auth_headers)).json()
        assert _skill(detail, "sql")["standing"] == "known"
        assert _skill(detail, "git")["standing"] == "learning"
        assert detail["fit"] == {"known": 1, "total": 4}

    listed = (await client.get(URL, headers=auth_headers)).json()
    assert next(i for i in listed if i["slug"] == "java-developer")["fit"]["known"] == 1


async def test_marks_are_refused_when_they_mean_nothing(client, session, user_id, auth_headers):
    await _woman(session, user_id)
    assert await _mark(client, auth_headers, "telepathy", "known") == 404
    assert await _mark(client, auth_headers, "sql", "mastered") == 422
    assert await _mark(client, {}, "sql", "known") == 401


async def test_erasure_removes_her_marks(client, session, user_id, auth_headers):
    await _woman(session, user_id)
    await _mark(client, auth_headers, "sql", "known")
    await retention.erase_user(session, user_id)
    assert await session.scalar(select(func.count()).select_from(ProfessionSkillMark)) == 0


async def test_programming_in_general_is_not_python(client, session, user_id, auth_headers):
    await _woman(session, user_id)
    for slug, aliases in (("programming", ["python"]), ("sql", ["sql"])):
        skill = Skill(
            slug=slug,
            name_i18n={"uz": slug, "ru": slug, "en": slug},
            category=SkillCategory.DIGITAL,
            dimensions=[],
            aliases=aliases,
        )
        session.add(skill)
        await session.flush()
        session.add(UserSkill(user_id=user_id, skill_id=skill.id, status=SkillStatus.SELF_REPORTED))
    await session.flush()
    detail = (await client.get(f"{URL}/python-developer", headers=auth_headers)).json()
    assert _skill(detail, "python")["standing"] == "missing"
    assert _skill(detail, "sql")["standing"] == "known"

    # Her own word wins over what the profile suggests.
    await _mark(client, auth_headers, "sql", "missing")
    detail = (await client.get(f"{URL}/python-developer", headers=auth_headers)).json()
    assert _skill(detail, "sql")["standing"] == "missing"


async def test_an_unknown_profession_is_404(client):
    assert (await client.get(f"{URL}/astronaut")).status_code == 404
