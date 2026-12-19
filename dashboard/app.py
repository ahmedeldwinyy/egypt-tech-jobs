"""Streamlit dashboard over the saved SQLite database.

Run it with the database already built:

    streamlit run dashboard/app.py

It reads ``db/jobs.sqlite`` (read-only) and never touches the network, so it
works offline from the saved data. Every number on the page comes from the same
SQL that produced ``results/``.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "jobs.sqlite"
CHARTS = ROOT / "results" / "charts"

st.set_page_config(page_title="Egyptian Tech Job Market", layout="wide")


@st.cache_data(show_spinner=False)
def load(table: str) -> pd.DataFrame:
    """Read a table from the SQLite database."""
    connection = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(f"SELECT * FROM {table}", connection)
    finally:
        connection.close()


@st.cache_data(show_spinner=False)
def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Run one read-only query."""
    connection = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(sql, connection, params=list(params))
    finally:
        connection.close()


if not DB_PATH.exists():
    st.error(
        "No database found. Run `./run_all.sh` first - the dashboard reads "
        "`db/jobs.sqlite` and never scrapes anything itself."
    )
    st.stop()

postings = load("postings")
skills = load("skills")

st.title("Egyptian Tech Job Market")
st.caption(
    f"{len(postings):,} technical postings · {len(skills):,} posting-skill pairs · "
    "built by a reproducible pipeline (collect → clean → SQLite → SQL → charts)"
)

# --- sidebar filters -------------------------------------------------------
st.sidebar.header("Filters")
families = sorted(postings["role_family"].dropna().unique())
chosen_families = st.sidebar.multiselect("Role family", families, default=families)
origins = st.sidebar.radio("Origin", ["All", "Egypt-based", "Remote"], index=0)
cities = sorted(postings.loc[postings["country"] == "Egypt", "city"].dropna().unique())
chosen_cities = st.sidebar.multiselect("City (Egypt-based postings)", cities, default=[])

filtered = postings[postings["role_family"].isin(chosen_families)]
if origins == "Egypt-based":
    filtered = filtered[filtered["country"] == "Egypt"]
elif origins == "Remote":
    filtered = filtered[filtered["country"] != "Egypt"]
if chosen_cities:
    filtered = filtered[filtered["city"].isin(chosen_cities)]

# --- KPIs ------------------------------------------------------------------
col1, col2, col3, col4 = st.columns(4)
col1.metric("Postings", f"{len(filtered):,}")
col2.metric("Companies", f"{filtered['company_norm'].nunique():,}")
col3.metric("With stated salary", f"{filtered['has_salary'].mean() * 100:.0f}%")
median_salary = filtered["salary_usd_annual_min"].median()
col4.metric("Median stated salary", f"${median_salary:,.0f}" if pd.notna(median_salary) else "n/a")

tab_skills, tab_roles, tab_places, tab_salary, tab_data = st.tabs(
    ["Skills", "Roles", "Places", "Salary", "Data"]
)

with tab_skills:
    subset = skills[skills["posting_id"].isin(filtered["posting_id"])]
    top = (
        subset.groupby("skill")
        .agg(postings=("posting_id", "nunique"), category=("category", "first"))
        .sort_values("postings", ascending=False)
        .head(20)
        .reset_index()
    )
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Most requested skills")
        st.bar_chart(top.set_index("skill")["postings"])
    with right:
        st.subheader("By category")
        by_category = (
            subset.groupby("category")["posting_id"].nunique().sort_values(ascending=False)
        )
        st.bar_chart(by_category)
    st.subheader("Skill table")
    st.dataframe(top, use_container_width=True, hide_index=True)

with tab_roles:
    left, right = st.columns(2)
    with left:
        st.subheader("Postings per role family")
        st.bar_chart(filtered["role_family"].value_counts())
    with right:
        st.subheader("Seniority mix")
        st.bar_chart(filtered["seniority"].value_counts())
    st.subheader("Remote share by role family")
    remote_share = (
        filtered.groupby("role_family")["is_remote"].mean().mul(100).round(1).sort_values()
    )
    st.bar_chart(remote_share)

with tab_places:
    egypt = filtered[filtered["country"] == "Egypt"]
    st.subheader("Egyptian postings by city")
    st.bar_chart(egypt["city"].value_counts().head(12))
    st.subheader("Postings by publication month")
    monthly = (
        filtered.dropna(subset=["posted_month"])
        .groupby(["posted_month", "country"])
        .size()
        .unstack(fill_value=0)
    )
    st.line_chart(monthly)

with tab_salary:
    paid = filtered[filtered["has_salary"].astype(bool)]
    if paid.empty:
        st.info("No postings with a stated salary match these filters.")
    else:
        st.caption(
            "Only postings that state a salary are shown. In this dataset those are mostly "
            "remote roles, so treat the numbers as a remote-market signal."
        )
        st.subheader("Stated salary by role family (USD/year)")
        st.dataframe(
            paid.groupby("role_family")["salary_usd_annual_min"]
            .describe()[["count", "25%", "50%", "75%", "max"]]
            .round(0)
            .sort_values("50%", ascending=False),
            use_container_width=True,
        )
        st.subheader("Distribution")
        st.bar_chart(paid["salary_usd_annual_min"].dropna())

with tab_data:
    st.subheader("Every posting (filtered)")
    st.dataframe(
        filtered[
            [
                "title",
                "company",
                "role_family",
                "seniority",
                "city",
                "country",
                "is_remote",
                "posted_date",
                "salary_usd_annual_min",
                "source",
                "url",
            ]
        ].sort_values("posted_date", ascending=False),
        use_container_width=True,
        hide_index=True,
        column_config={"url": st.column_config.LinkColumn("link")},
    )
    st.download_button(
        "Download this view as CSV",
        filtered.to_csv(index=False).encode("utf-8"),
        file_name="filtered_postings.csv",
        mime="text/csv",
    )

st.divider()
st.caption(
    "Static chart exports live in `results/charts/`; the numbers behind every tab come "
    "from `db/jobs.sqlite`, which `./run_all.sh` rebuilds from cached raw responses."
)
