"""Stage 4 - analysis.

Runs every ``queries/*.sql`` file against the SQLite database and writes one CSV
per query into ``results/``. Nothing is computed in Python that SQL can answer,
so the numbers in the report can be re-derived by hand from the database.

Also writes ``results/findings.json``: the handful of headline numbers the
report quotes, computed from the query outputs (never typed by hand).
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

FINDINGS_JSON = config.RESULTS_DIR / "findings.json"


def run_queries(
    db_path: Path = config.DB_PATH,
    queries_dir: Path = config.QUERIES_DIR,
    results_dir: Path = config.RESULTS_DIR,
) -> dict[str, pd.DataFrame]:
    """Execute every .sql file in ``queries_dir`` and save each result as CSV."""
    config.ensure_dirs()
    connection = sqlite3.connect(db_path)
    outputs: dict[str, pd.DataFrame] = {}
    for path in sorted(queries_dir.glob("*.sql")):
        sql = path.read_text(encoding="utf-8")
        frame = pd.read_sql_query(sql, connection)
        outputs[path.stem] = frame
        frame.to_csv(results_dir / f"{path.stem}.csv", index=False)
        log.info("%-40s %4d rows", path.name, len(frame))
    connection.close()
    return outputs


def _pct(numerator: float, denominator: float) -> float:
    return round(100.0 * numerator / denominator, 1) if denominator else 0.0


def compute_findings(outputs: dict[str, pd.DataFrame]) -> dict:
    """Pull the headline numbers out of the query results.

    Every value here is read from a query output. If a query returns nothing the
    key is simply absent, and the report skips that sentence rather than showing
    a made-up figure.
    """
    findings: dict = {"generated_at": datetime.now(timezone.utc).isoformat()}
    top_skills = outputs.get("01_top_skills_overall")
    if top_skills is not None and not top_skills.empty:
        findings["top_skills"] = top_skills.head(10).to_dict(orient="records")

    salary_cov = outputs.get("12_salary_coverage_by_source")
    if salary_cov is not None and not salary_cov.empty:
        total = int(salary_cov["n_postings"].sum())
        with_salary = int(salary_cov["n_with_salary"].sum())
        findings["salary_coverage"] = {
            "postings": total,
            "with_salary": with_salary,
            "pct": _pct(with_salary, total),
            "by_source": salary_cov.to_dict(orient="records"),
        }

    llm = outputs.get("03_llm_share_over_time")
    if llm is not None and not llm.empty:
        first, last = llm.iloc[0], llm.iloc[-1]
        findings["llm_trend"] = {
            "first_month": first["posted_month"],
            "first_pct": float(first["pct_llm"]),
            "first_n": int(first["n_llm_postings"]),
            "last_month": last["posted_month"],
            "last_pct": float(last["pct_llm"]),
            "last_n": int(last["n_llm_postings"]),
            "months": llm.to_dict(orient="records"),
        }

    cities = outputs.get("05_city_distribution")
    if cities is not None and not cities.empty:
        top = cities.iloc[0]
        findings["city_concentration"] = {
            "top_city": top["city"],
            "top_city_n": int(top["n_postings"]),
            "top_city_pct": float(top["pct_of_egypt"]),
            "top3_pct": round(float(cities.head(3)["pct_of_egypt"].sum()), 1),
            "cities": cities.to_dict(orient="records"),
        }

    salary = outputs.get("04_salary_by_role_family")
    if salary is not None and not salary.empty:
        findings["salary_by_role"] = salary.to_dict(orient="records")

    remote = outputs.get("07_remote_vs_onsite")
    if remote is not None and not remote.empty:
        findings["remote_by_role"] = remote.to_dict(orient="records")

    mix = outputs.get("14_role_family_mix")
    if mix is not None and not mix.empty:
        findings["role_mix"] = mix.to_dict(orient="records")

    cooc = outputs.get("08_skill_cooccurrence")
    if cooc is not None and not cooc.empty:
        findings["top_skill_pairs"] = cooc.head(10).to_dict(orient="records")

    combo = outputs.get("09_python_sql_combo")
    if combo is not None and not combo.empty:
        findings["python_sql"] = combo.to_dict(orient="records")

    companies = outputs.get("06_top_companies")
    if companies is not None and not companies.empty:
        findings["top_companies"] = companies.head(10).to_dict(orient="records")

    monthly = outputs.get("10_monthly_volume")
    if monthly is not None and not monthly.empty:
        findings["monthly_volume"] = monthly.to_dict(orient="records")

    seniority = outputs.get("11_seniority_by_family")
    if seniority is not None and not seniority.empty:
        findings["seniority"] = seniority.to_dict(orient="records")

    remote_skills = outputs.get("13_skills_remote_vs_local")
    if remote_skills is not None and not remote_skills.empty:
        findings["remote_vs_local_skills"] = remote_skills.to_dict(orient="records")

    skills_by_family = outputs.get("02_top_skills_by_role_family")
    if skills_by_family is not None and not skills_by_family.empty:
        findings["skills_by_family"] = skills_by_family.to_dict(orient="records")

    FINDINGS_JSON.write_text(json.dumps(findings, indent=2, default=str), encoding="utf-8")
    return findings


def run() -> dict:
    """Run all queries and compute the findings file."""
    outputs = run_queries()
    findings = compute_findings(outputs)
    log.info("analysis complete: %d query outputs", len(outputs))
    return findings
