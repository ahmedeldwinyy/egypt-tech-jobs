"""Tests for cleaning: role families, salary parsing, locations, company keys."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from egypt_jobs.locations import normalise_location  # noqa: E402
from egypt_jobs.normalize import normalise_company  # noqa: E402
from egypt_jobs.roles import NON_TECH, classify_role, classify_seniority  # noqa: E402
from egypt_jobs.salary import enrich_salary, parse_salary  # noqa: E402

RATES = {"USD": 1.0, "EGP": 50.0, "EUR": 0.9, "GBP": 0.8}


# --- role families ---------------------------------------------------------
def test_role_family_specific_beats_generic():
    assert classify_role("Senior Machine Learning Engineer") == "ML / AI Engineer"
    assert classify_role("Data Engineer (Spark)") == "Data Engineer"
    assert classify_role("Backend Software Engineer") == "Software Engineer"


def test_non_tech_titles_are_rejected():
    assert classify_role("Financial Analyst") == NON_TECH
    assert classify_role("Sales Engineer") == NON_TECH
    assert classify_role("Civil Engineer") == NON_TECH


def test_seniority_detection():
    assert classify_seniority("Junior Data Analyst") == "Junior"
    assert classify_seniority("Senior Backend Engineer") == "Senior"
    assert classify_seniority("Engineering Manager") == "Manager"
    assert classify_seniority("Data Analyst") == "Unspecified"


# --- salary ----------------------------------------------------------------
def test_parse_usd_range_with_k_suffix():
    salary = parse_salary("$120k - $150k per year")
    assert salary is not None
    assert (salary.min_amount, salary.max_amount) == (120_000, 150_000)
    assert salary.currency == "USD"
    assert salary.period == "year"


def test_parse_monthly_local_currency():
    salary = parse_salary("EGP 25,000 - 35,000 monthly")
    assert salary is not None
    assert salary.currency == "EGP"
    assert salary.period == "month"
    assert salary.min_amount == 25_000


def test_parse_rejects_non_salary_numbers():
    assert parse_salary("We serve 2024 clients since 2019") is None


def test_enrich_salary_converts_to_usd_annual():
    result = enrich_salary("EGP 30,000 monthly", RATES)
    assert result["salary_currency"] == "EGP"
    assert result["salary_source"] == "field"
    # 30,000 * 12 / 50 = 7,200 USD
    assert round(result["salary_usd_annual_min"]) == 7_200


def test_enrich_salary_returns_nulls_when_absent():
    result = enrich_salary(None, RATES)
    assert result["salary_usd_annual_min"] is None
    assert result["salary_source"] is None


# --- locations -------------------------------------------------------------
def test_city_from_governorate_string():
    location = normalise_location("Nasr City, Al Qāhirah, EG", "talent_eg")
    assert location["city"] == "Nasr City"
    assert location["governorate"] == "Cairo"
    assert location["country"] == "Egypt"


def test_remote_board_row_is_marked_remote():
    location = normalise_location("Worldwide", "remotive", {"remote_scope": "worldwide"})
    assert location["is_remote"] is True
    assert location["country"] == "Remote (global)"


def test_unknown_location_is_not_guessed():
    location = normalise_location("Narnia", "talent_eg")
    assert location["city"] == "Unknown"


# --- company keys ----------------------------------------------------------
def test_company_normalisation_strips_legal_suffixes():
    assert normalise_company("Sumerge S.A.E.") == "sumerge"
    assert normalise_company("Acme Technologies LLC") == "acme"
    assert normalise_company("Acme") == normalise_company("ACME, Inc.")
