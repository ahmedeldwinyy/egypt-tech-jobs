"""Stage 2 - cleaning.

Takes the raw records collectors stored and produces one tidy table plus a long
``skills`` table. Everything the downstream stages rely on is decided here, once:

* role family and seniority (``roles.py``)
* city / governorate / remote flag (``locations.py``)
* salary parsing and USD conversion (``salary.py``)
* skill extraction against the controlled vocabulary (``skills.py``)
* de-duplication, including the same job advertised by two aggregators

The output is ``data/processed/postings.csv`` (+ ``skills.csv``) and a
machine-readable ``cleaning_report.json`` that records how many rows each rule
removed, so the report can state the funnel instead of implying it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from . import config
from .collect import load_raw_postings
from .locations import normalise_location
from .roles import NON_TECH, OTHER, classify_role, classify_seniority
from .salary import enrich_salary, load_fx_rates
from .skills import extract_skills, skill_categories
from .store import RawPosting

log = logging.getLogger(__name__)

POSTINGS_CSV = config.PROCESSED_DIR / "postings.csv"
SKILLS_CSV = config.PROCESSED_DIR / "skills.csv"
REPORT_JSON = config.PROCESSED_DIR / "cleaning_report.json"
SCHEMA_MD = config.PROCESSED_DIR / "schema.md"

LEGAL_SUFFIXES = re.compile(
    r"\b(sae|s\.?a\.?e\.?|llc|ltd|limited|inc|gmbh|corp|corporation|co\.|company|"
    r"technologies|technology|solutions|software|systems|group|holding|for|"
    r"information|services|consulting|egypt)\b",
    re.IGNORECASE,
)

# Titles that are too generic to be a real posting on their own.
MIN_TITLE_LEN = 3


def _clean_text(value: str | None) -> str | None:
    """Collapse whitespace and normalise unicode, keeping the text readable."""
    if not value:
        return None
    text = unicodedata.normalize("NFKC", str(value))
    text = text.replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip() or None


def normalise_company(name: str | None) -> str | None:
    """A comparison key for company names ("Sumerge S.A.E." -> "sumerge")."""
    if not name:
        return None
    text = _clean_text(name) or ""
    text = re.sub(r"\.", "", text)  # "S.A.E." -> "SAE" before suffixes are matched
    text = re.sub(r"[^\w\s&]", " ", text)
    text = LEGAL_SUFFIXES.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text or None


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def posting_id(source: str, source_job_id: str) -> str:
    """A stable, source-independent ID so re-runs update rather than duplicate."""
    digest = hashlib.sha1(f"{source}:{source_job_id}".encode("utf-8")).hexdigest()[:12]
    return f"{source}-{digest}"


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except ValueError:
        match = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(value))
        if match:
            return date.fromisoformat(match.group(0))
    return None


def _is_plausible_posting(row: RawPosting) -> tuple[bool, str]:
    """Cheap quality gates, each returning the reason when it rejects."""
    title = _clean_text(row.title) or ""
    if len(title) < MIN_TITLE_LEN:
        return False, "title_too_short"
    if not row.url.startswith("http"):
        return False, "missing_url"
    posted = _parse_date(row.posted_date)
    if posted and posted > date.today():
        return False, "future_date"
    return True, ""


def build_dataframe(postings: list[RawPosting]) -> tuple[pd.DataFrame, dict]:
    """Clean raw postings into the tidy postings table.

    Returns the dataframe and a report describing every row that was dropped.
    """
    rates = load_fx_rates(config.RAW_DIR / "fx" / "rates.json")
    report = {
        "raw_rows": len(postings),
        "dropped": {},
        "duplicates_removed": 0,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    rows: list[dict] = []

    def drop(reason: str) -> None:
        report["dropped"][reason] = report["dropped"].get(reason, 0) + 1

    for raw in postings:
        ok, reason = _is_plausible_posting(raw)
        if not ok:
            drop(reason)
            continue
        title = _clean_text(raw.title) or ""
        description = _clean_text(raw.description)
        family = classify_role(title, description)
        if family == NON_TECH:
            drop("non_tech_role")
            continue
        if family == OTHER:
            # A title we cannot place in a tech family is not evidence about the
            # tech market. Counted and dropped rather than lumped into a bucket.
            drop("unclassified_title")
            continue
        location = normalise_location(raw.location_raw, raw.source, raw.extra or {})
        salary = enrich_salary(raw.salary_raw, rates, description)
        posted = _parse_date(raw.posted_date)
        skills = extract_skills(f"{title}\n{description or ''}")
        company = _clean_text(raw.company)
        rows.append(
            {
                "posting_id": posting_id(raw.source, raw.source_job_id),
                "source": raw.source,
                "source_job_id": raw.source_job_id,
                "url": raw.url,
                "title": title,
                "title_norm": _slug(title),
                "company": company,
                "company_norm": normalise_company(company),
                "role_family": family,
                "seniority": classify_seniority(title, description),
                "city": location["city"],
                "governorate": location["governorate"],
                "country": location["country"],
                "location_raw": _clean_text(raw.location_raw),
                "is_remote": location["is_remote"],
                "remote_scope": (raw.extra or {}).get("remote_scope", location["remote_scope"]),
                "employment_type": _clean_text(raw.employment_type),
                "posted_date": posted.isoformat() if posted else None,
                "posted_month": posted.strftime("%Y-%m") if posted else None,
                "source_query": raw.source_query,
                "description": description,
                "description_len": len(description or ""),
                **salary,
                "n_skills": len(skills),
                "skills": ";".join(skills),
            }
        )

    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame, report

    # --- de-duplication ----------------------------------------------------
    before = len(frame)
    frame = frame.sort_values(
        ["description_len", "posted_date"], ascending=[False, True], na_position="last"
    )
    frame = frame.drop_duplicates(subset=["posting_id"], keep="first")
    # The same job often appears twice: once on the Egypt aggregator, once on a
    # remote board. Compare on company + title + city, keeping the richest row.
    dedupe_key = frame["company_norm"].fillna("") + "|" + frame["title_norm"] + "|" + frame["city"].fillna("")
    frame = frame.loc[~dedupe_key.duplicated(keep="first")]
    report["duplicates_removed"] = before - len(frame)

    # --- final shaping -----------------------------------------------------
    frame = frame.sort_values(["posted_date", "posting_id"], ascending=[False, True])
    frame = frame.reset_index(drop=True)
    frame["days_old"] = frame["posted_date"].map(
        lambda value: (date.today() - date.fromisoformat(value)).days if value else None
    )
    frame["has_salary"] = frame["salary_usd_annual_min"].notna()
    report["kept_rows"] = len(frame)
    report["by_source"] = frame["source"].value_counts().to_dict()
    report["by_role_family"] = frame["role_family"].value_counts().to_dict()
    report["salary_coverage"] = round(float(frame["has_salary"].mean()), 4)
    report["date_range"] = {
        "min": frame["posted_date"].min(),
        "max": frame["posted_date"].max(),
    }
    return frame, report


def build_skills_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Long-format skills table: one row per (posting, skill)."""
    categories = skill_categories()
    records = []
    for row in frame.itertuples():
        for skill in (row.skills.split(";") if row.skills else []):
            if not skill:
                continue
            records.append(
                {
                    "posting_id": row.posting_id,
                    "skill": skill,
                    "category": categories.get(skill, "Other"),
                    "role_family": row.role_family,
                    "posted_month": row.posted_month,
                    "is_remote": row.is_remote,
                    "source": row.source,
                }
            )
    return pd.DataFrame(records)


def write_schema_doc(frame: pd.DataFrame, skills: pd.DataFrame) -> None:
    """Write the human-readable schema description next to the data."""
    from .skills import vocabulary_table

    lines = [
        "# Processed data schema",
        "",
        "Generated by `src/egypt_jobs/normalize.py`; do not edit by hand.",
        "",
        f"Rows: **{len(frame):,}** postings, **{len(skills):,}** posting-skill pairs.",
        "",
        "## postings.csv",
        "",
        "| column | type | description |",
        "| --- | --- | --- |",
        "| posting_id | text | stable hash of source + source job id |",
        "| source | text | collector that produced the row |",
        "| url | text | link to the original posting |",
        "| title | text | posting title as published, whitespace-normalised |",
        "| company / company_norm | text | company name, and a comparison key with legal suffixes stripped |",
        "| role_family | text | classified from the title (see roles.py) |",
        "| seniority | text | Intern / Junior / Mid / Senior / Lead / Manager / Unspecified |",
        "| city / governorate / country | text | normalised from the source's location string |",
        "| is_remote | bool | location text or source indicates remote |",
        "| remote_scope | text | worldwide / emea / mena / africa / egypt / unspecified |",
        "| posted_date / posted_month | date / text | date the posting was published (UTC) |",
        "| days_old | int | days between posting date and the cleaning run |",
        "| description | text | posting text, HTML stripped, whitespace collapsed |",
        "| salary_min / salary_max | float | amounts as stated, in the stated currency |",
        "| salary_currency / salary_period | text | ISO code / hour|day|week|month|year |",
        "| salary_usd_annual_min/max | float | converted with the cached FX table |",
        "| salary_source | text | field (structured) or description (parsed from prose) |",
        "| has_salary | bool | whether a USD annual figure could be derived |",
        "| n_skills / skills | int / text | number of vocabulary skills, `;`-separated names |",
        "",
        "## skills.csv",
        "",
        "| column | type | description |",
        "| --- | --- | --- |",
        "| posting_id | text | foreign key into postings.csv |",
        "| skill | text | vocabulary term |",
        "| category | text | vocabulary category |",
        "| role_family / posted_month / is_remote / source | text | denormalised for fast grouping |",
        "",
        "## Skill vocabulary",
        "",
        f"{len(vocabulary_table())} terms are matched case-insensitively with word boundaries.",
        "",
        "| skill | category | patterns |",
        "| --- | --- | --- |",
    ]
    for row in vocabulary_table():
        lines.append(f"| {row['skill']} | {row['category']} | `{row['patterns']}` |")
    SCHEMA_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run() -> dict:
    """Clean the raw store and write processed data. Returns the cleaning report."""
    config.ensure_dirs()
    raw = load_raw_postings()
    if not raw:
        raise SystemExit("no raw postings found - run `python -m egypt_jobs.cli collect` first")
    frame, report = build_dataframe(raw)
    skills = build_skills_table(frame)
    frame.to_csv(POSTINGS_CSV, index=False)
    skills.to_csv(SKILLS_CSV, index=False)
    write_schema_doc(frame, skills)
    REPORT_JSON.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    log.info(
        "cleaned %d raw rows -> %d postings (%d duplicates removed)",
        report["raw_rows"],
        report.get("kept_rows", 0),
        report["duplicates_removed"],
    )
    return report
