"""Stage 3 - storage.

Loads the tidy CSVs into a SQLite database with a small, explicit schema:

``postings``   one row per posting
``skills``     one row per (posting, skill)
``companies``  one row per company, with its posting count
``runs``       provenance for each pipeline stage (what ran, when, how many rows)

SQLite is deliberate: it needs no server, the file is a few megabytes, it is
queryable with plain SQL (see ``queries/``), and the dashboard can read it
without re-running anything.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import config

log = logging.getLogger(__name__)

SCHEMA = """
DROP TABLE IF EXISTS postings;
DROP TABLE IF EXISTS skills;
DROP TABLE IF EXISTS companies;
DROP TABLE IF EXISTS runs;

CREATE TABLE postings (
    posting_id            TEXT PRIMARY KEY,
    source                TEXT NOT NULL,
    url                   TEXT NOT NULL,
    title                 TEXT NOT NULL,
    company               TEXT,
    company_norm          TEXT,
    role_family           TEXT NOT NULL,
    seniority             TEXT,
    city                  TEXT,
    governorate           TEXT,
    country               TEXT,
    is_remote             INTEGER NOT NULL DEFAULT 0,
    remote_scope          TEXT,
    employment_type       TEXT,
    posted_date           TEXT,
    posted_month          TEXT,
    days_old              INTEGER,
    description_len       INTEGER,
    salary_min            REAL,
    salary_max            REAL,
    salary_currency       TEXT,
    salary_period         TEXT,
    salary_usd_annual_min REAL,
    salary_usd_annual_max REAL,
    salary_source         TEXT,
    has_salary            INTEGER NOT NULL DEFAULT 0,
    n_skills              INTEGER,
    source_query          TEXT,
    description           TEXT
);

CREATE TABLE skills (
    posting_id  TEXT NOT NULL REFERENCES postings(posting_id),
    skill       TEXT NOT NULL,
    category    TEXT,
    PRIMARY KEY (posting_id, skill)
);

CREATE TABLE companies (
    company_norm    TEXT PRIMARY KEY,
    company_display TEXT,
    n_postings      INTEGER,
    role_families   TEXT,
    cities          TEXT
);

CREATE TABLE runs (
    run_id      TEXT PRIMARY KEY,
    stage       TEXT,
    finished_at TEXT,
    metrics     TEXT
);

CREATE INDEX idx_postings_role      ON postings(role_family);
CREATE INDEX idx_postings_month     ON postings(posted_month);
CREATE INDEX idx_postings_city      ON postings(city);
CREATE INDEX idx_postings_company   ON postings(company_norm);
CREATE INDEX idx_postings_remote    ON postings(is_remote);
CREATE INDEX idx_skills_skill       ON skills(skill);
CREATE INDEX idx_skills_category    ON skills(category);
"""

POSTING_COLUMNS = [
    "posting_id", "source", "url", "title", "company", "company_norm", "role_family",
    "seniority", "city", "governorate", "country", "is_remote", "remote_scope",
    "employment_type", "posted_date", "posted_month", "days_old", "description_len",
    "salary_min", "salary_max", "salary_currency", "salary_period",
    "salary_usd_annual_min", "salary_usd_annual_max", "salary_source", "has_salary",
    "n_skills", "source_query", "description",
]


def connect(path: Path = config.DB_PATH) -> sqlite3.Connection:
    """Open the database (read-only callers should pass ``mode=ro`` URIs)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def build_companies(frame: pd.DataFrame) -> pd.DataFrame:
    """Aggregate company-level facts into their own table."""
    named = frame[frame["company_norm"].notna() & (frame["company_norm"] != "")]
    grouped = (
        named.groupby("company_norm")
        .agg(
            company_display=("company", "first"),
            n_postings=("posting_id", "count"),
            role_families=("role_family", lambda values: ", ".join(sorted(set(values)))),
            cities=("city", lambda values: ", ".join(sorted({v for v in values if v}))),
        )
        .reset_index()
        .sort_values("n_postings", ascending=False)
    )
    return grouped


def record_run(connection: sqlite3.Connection, stage: str, metrics: dict) -> None:
    """Append a provenance row for a pipeline stage."""
    connection.execute(
        "INSERT OR REPLACE INTO runs (run_id, stage, finished_at, metrics) VALUES (?, ?, ?, ?)",
        (
            f"{stage}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}",
            stage,
            datetime.now(timezone.utc).isoformat(),
            json.dumps(metrics, default=str),
        ),
    )


def load(
    postings_csv: Path = config.PROCESSED_DIR / "postings.csv",
    skills_csv: Path = config.PROCESSED_DIR / "skills.csv",
    db_path: Path = config.DB_PATH,
) -> dict:
    """Rebuild the database from the processed CSVs. Returns row counts."""
    frame = pd.read_csv(postings_csv)
    skills = pd.read_csv(skills_csv)
    companies = build_companies(frame)

    for column in ("is_remote", "has_salary"):
        frame[column] = frame[column].astype(int)
    frame = frame.reindex(columns=POSTING_COLUMNS)

    if db_path.exists():
        db_path.unlink()
    connection = connect(db_path)
    with connection:
        connection.executescript(SCHEMA)
        frame.to_sql("postings", connection, if_exists="append", index=False)
        skills.reindex(columns=["posting_id", "skill", "category"]).to_sql(
            "skills", connection, if_exists="append", index=False
        )
        companies.to_sql("companies", connection, if_exists="append", index=False)
        record_run(
            connection,
            "load",
            {
                "postings": len(frame),
                "skills": len(skills),
                "companies": len(companies),
                "sources": frame["source"].value_counts().to_dict(),
            },
        )
    connection.close()
    log.info("loaded %d postings, %d skill rows, %d companies into %s",
             len(frame), len(skills), len(companies), db_path)
    return {"postings": len(frame), "skills": len(skills), "companies": len(companies)}
