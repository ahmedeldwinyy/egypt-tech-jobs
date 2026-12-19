"""Tests for the skill vocabulary and extraction."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from egypt_jobs.skills import SKILLS, extract_skills, skill_categories  # noqa: E402


def test_extracts_obvious_stack():
    text = "We need Python, SQL and Docker experience; pandas a plus."
    assert set(extract_skills(text)) >= {"Python", "SQL", "Docker", "pandas"}


def test_sql_is_not_matched_inside_mysql_or_postgres():
    skills = set(extract_skills("MySQL and PostgreSQL administration"))
    assert "SQL" not in skills
    assert {"MySQL", "PostgreSQL"} <= skills


def test_java_is_not_matched_inside_javascript():
    assert "Java" not in extract_skills("Strong JavaScript skills")
    assert "JavaScript" in extract_skills("Strong JavaScript skills")


def test_llm_family_terms():
    skills = set(extract_skills("Experience with RAG pipelines and LangChain, plus prompt engineering"))
    assert {"RAG", "LangChain", "Prompt Engineering"} <= skills


def test_case_insensitive_and_empty_input():
    assert "AWS" in extract_skills("aws certified")
    assert extract_skills("") == []
    assert extract_skills(None) == []


def test_output_is_sorted_and_unique():
    skills = extract_skills("python Python PYTHON sql")
    assert skills == sorted(set(skills))


def test_every_skill_has_a_category():
    categories = skill_categories()
    for skill in SKILLS:
        assert skill.name in categories
        assert categories[skill.name]
