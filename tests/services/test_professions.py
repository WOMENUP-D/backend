"""The professions file, held to the catalogue it promises courses from."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app import import_courses
from app.seed_skills import CATALOGUE
from app.services import professions
from app.services.uzbek import to_new_alphabet

ROOT = Path(__file__).resolve().parents[2]

#: Skills the catalogue honestly has nothing for. Adding a course means
#: removing it from here; a new gap has to be admitted here first.
KNOWN_GAPS = {
    ("data-analyst", "power-bi"),
    ("accountant", "uz-tax"),
    ("marketer", "smm"),
}


@pytest.fixture(scope="module")
def items():
    return professions.parse(json.loads((ROOT / "data" / "professions.json").read_text("utf-8")))


def test_ten_professions_with_unique_slugs(items):
    assert len(items) == 10
    assert len({item.slug for item in items}) == 10
    for item in items:
        slugs = [skill.slug for skill in item.skills]
        assert len(slugs) == len(set(slugs)), item.slug
        assert sum(skill.core for skill in item.skills) >= 3, item.slug
        assert item.vacancy_query.strip()


def test_every_course_is_published_in_the_shipped_catalogue(items):
    records = json.loads((ROOT / "data" / "partner_courses.json").read_text("utf-8"))
    rows = [import_courses.clean(record, i) for i, record in enumerate(records)]
    published = {row["slug"] for row in rows if row["is_published"]}
    missing = {
        (item.slug, skill.slug, slug)
        for item in items
        for skill in item.skills
        for slug in skill.courses
        if slug not in published
    }
    assert not missing


def test_only_the_admitted_gaps_have_no_course(items):
    gaps = {(i.slug, s.slug) for i in items for s in i.skills if not s.courses}
    assert gaps == KNOWN_GAPS


def test_taxonomy_skills_exist(items):
    known = {entry["slug"] for entry in CATALOGUE}
    used = {skill.skill for item in items for skill in item.skills if skill.skill}
    assert used <= known


def test_words_are_in_three_languages_and_the_reformed_alphabet(items):
    for item in items:
        words = [item.title_i18n, item.summary_i18n]
        for skill in item.skills:
            words += [skill.name_i18n, *([skill.note_i18n] if skill.note_i18n else [])]
        for entry in words:
            assert all(entry[lang].strip() for lang in ("uz", "ru", "en")), item.slug
            assert entry["uz"] == to_new_alphabet(entry["uz"])


def test_a_shared_skill_means_the_same_everywhere(items):
    """A mark holds across professions, so one slug must be one skill."""
    names: dict[str, dict] = {}
    for item in items:
        for skill in item.skills:
            assert names.setdefault(skill.slug, skill.name_i18n) == skill.name_i18n, skill.slug


def test_every_salary_is_sourced_and_makes_sense(items):
    for item in items:
        pay = item.salary
        assert pay.source.url.startswith("https://") and pay.source.name, item.slug
        # A range or a floor, or one typical figure — never both, never neither.
        assert (pay.low is None) != (pay.typical is None), item.slug
        if pay.high is not None:
            assert pay.low is not None and pay.low < pay.high, item.slug
