"""Stage 5 - charts.

Eight PNGs, one per question the report answers. Charts read the saved query
outputs (and, for the salary box plot, the database itself) so they can be
regenerated without re-running the analysis logic.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless: no display needed on a server or in CI
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from . import config  # noqa: E402

log = logging.getLogger(__name__)

ACCENT = "#1f4e79"
ACCENT_LIGHT = "#4a90c2"
WARM = "#c0504d"
GREY = "#8c8c8c"

plt.rcParams.update(
    {
        "figure.dpi": 130,
        "savefig.dpi": 130,
        "font.size": 9,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linestyle": ":",
    }
)


def _load(name: str) -> pd.DataFrame:
    path = config.RESULTS_DIR / f"{name}.csv"
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def _save(fig: plt.Figure, name: str) -> Path:
    path = config.CHARTS_DIR / name
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    log.info("chart written: %s", path.name)
    return path


def chart_top_skills() -> Path | None:
    frame = _load("01_top_skills_overall").head(20)
    if frame.empty:
        return None
    frame = frame.sort_values("n_postings")
    fig, ax = plt.subplots(figsize=(7.2, 6))
    ax.barh(frame["skill"], frame["n_postings"], color=ACCENT)
    for y, (value, pct) in enumerate(zip(frame["n_postings"], frame["pct_of_postings"])):
        ax.text(value + 0.4, y, f"{value} ({pct}%)", va="center", fontsize=7.5, color="#333")
    ax.set_xlabel("Postings mentioning the skill")
    ax.set_title("The 20 most requested skills across all postings")
    ax.set_xlim(0, frame["n_postings"].max() * 1.22)
    return _save(fig, "01_top_skills.png")


def chart_skills_by_family() -> Path | None:
    frame = _load("02_top_skills_by_role_family")
    if frame.empty:
        return None
    top_skills = (
        _load("01_top_skills_overall").head(12)["skill"].tolist()
        if not _load("01_top_skills_overall").empty
        else frame["skill"].unique()[:12].tolist()
    )
    pivot = (
        frame[frame["skill"].isin(top_skills)]
        .pivot_table(index="skill", columns="role_family", values="n_postings", fill_value=0)
    )
    if pivot.empty:
        return None
    order = [s for s in top_skills if s in pivot.index]
    pivot = pivot.loc[order]
    fig, ax = plt.subplots(figsize=(9, 5.2))
    image = ax.imshow(pivot.values, cmap="Blues", aspect="auto")
    ax.set_xticks(range(pivot.shape[1]))
    ax.set_xticklabels(pivot.columns, rotation=35, ha="right")
    ax.set_yticks(range(pivot.shape[0]))
    ax.set_yticklabels(pivot.index)
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            value = pivot.values[i, j]
            if value:
                ax.text(j, i, int(value), ha="center", va="center", fontsize=7,
                        color="white" if value > pivot.values.max() * 0.55 else "#222")
    ax.set_title("Where each skill is asked for, by role family (postings)")
    ax.grid(False)
    fig.colorbar(image, ax=ax, shrink=0.75, label="postings")
    return _save(fig, "02_skills_by_role_family.png")


def chart_llm_trend() -> Path | None:
    frame = _load("03_llm_share_over_time")
    if frame.empty or len(frame) < 2:
        return None
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.plot(frame["posted_month"], frame["pct_llm"], marker="o", color=WARM, linewidth=2)
    for x, (pct, n, total) in enumerate(zip(frame["pct_llm"], frame["n_llm_postings"], frame["n_postings"])):
        ax.annotate(f"{pct:.0f}%\n({n}/{total})", (x, pct), textcoords="offset points",
                    xytext=(0, 9), ha="center", fontsize=7, color="#444")
    ax.set_ylabel("% of postings mentioning LLM/GenAI")
    ax.set_title("Share of postings mentioning LLM or GenAI terms, by posting month")
    ax.set_ylim(0, max(12, frame["pct_llm"].max() * 1.35))
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    return _save(fig, "03_llm_share_over_time.png")


def chart_salary_box() -> Path | None:
    connection = sqlite3.connect(config.DB_PATH)
    frame = pd.read_sql_query(
        "SELECT role_family, salary_usd_annual_min AS usd FROM postings "
        "WHERE has_salary = 1 AND salary_usd_annual_min IS NOT NULL",
        connection,
    )
    connection.close()
    if frame.empty:
        return None
    groups = [
        (family, values["usd"].values)
        for family, values in frame.groupby("role_family")
        if len(values) >= 3
    ]
    if not groups:
        return None
    groups.sort(key=lambda item: pd.Series(item[1]).median())
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    box = ax.boxplot([values for _, values in groups], vert=False, patch_artist=True,
                     labels=[family for family, _ in groups], widths=0.6,
                     medianprops={"color": "#111", "linewidth": 1.6})
    for patch in box["boxes"]:
        patch.set_facecolor(ACCENT_LIGHT)
        patch.set_alpha(0.75)
    ax.set_xlabel("Stated salary, USD per year (converted at the cached FX rate)")
    ax.set_title("Salary spread by role family (only postings that state a salary)")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v/1000:.0f}k"))
    return _save(fig, "04_salary_by_role_family.png")


def chart_cities() -> Path | None:
    frame = _load("05_city_distribution").head(12)
    if frame.empty:
        return None
    frame = frame.sort_values("n_postings")
    fig, ax = plt.subplots(figsize=(7.4, 4.6))
    colors = [ACCENT if city != "Unknown" else GREY for city in frame["city"]]
    ax.barh(frame["city"], frame["n_postings"], color=colors)
    for y, (value, pct) in enumerate(zip(frame["n_postings"], frame["pct_of_egypt"])):
        ax.text(value + 0.3, y, f"{value} ({pct}%)", va="center", fontsize=7.5, color="#333")
    ax.set_xlabel("Postings")
    ax.set_title("Egyptian tech postings by city")
    ax.set_xlim(0, frame["n_postings"].max() * 1.25)
    return _save(fig, "05_city_distribution.png")


def chart_monthly_volume() -> Path | None:
    frame = _load("10_monthly_volume")
    if frame.empty:
        return None
    fig, ax = plt.subplots(figsize=(8.4, 4))
    ax.bar(frame["posted_month"], frame["n_local"], label="Egypt-based", color=ACCENT)
    ax.bar(frame["posted_month"], frame["n_remote"], bottom=frame["n_local"],
           label="Remote (open to Egypt)", color=ACCENT_LIGHT)
    ax.set_ylabel("Postings")
    ax.set_title("Postings by publication month and origin")
    ax.legend(frameon=False)
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    return _save(fig, "06_monthly_volume.png")


def chart_remote_share() -> Path | None:
    frame = _load("07_remote_vs_onsite")
    if frame.empty:
        return None
    frame = frame.sort_values("pct_remote")
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    ax.barh(frame["role_family"], frame["pct_remote"], color=ACCENT_LIGHT)
    for y, (pct, n, remote) in enumerate(zip(frame["pct_remote"], frame["n_postings"], frame["n_remote"])):
        ax.text(pct + 0.5, y, f"{pct:.0f}% ({remote}/{n})", va="center", fontsize=7.5, color="#333")
    ax.set_xlabel("% of postings that are remote")
    ax.set_title("Remote share by role family")
    ax.set_xlim(0, max(10, frame["pct_remote"].max() * 1.3))
    return _save(fig, "07_remote_share_by_role.png")


def chart_top_companies() -> Path | None:
    frame = _load("06_top_companies").head(15)
    if frame.empty:
        return None
    frame = frame.sort_values("n_postings")
    fig, ax = plt.subplots(figsize=(7.6, 4.8))
    ax.barh(frame["company_display"], frame["n_postings"], color=ACCENT)
    for y, value in enumerate(frame["n_postings"]):
        ax.text(value + 0.08, y, str(int(value)), va="center", fontsize=7.5, color="#333")
    ax.set_xlabel("Open technical postings in the sample")
    ax.set_title("Companies posting the most technical roles")
    return _save(fig, "08_top_companies.png")


def run() -> list[Path]:
    """Draw every chart and return the paths that were written."""
    config.ensure_dirs()
    config.CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    written = [
        path
        for path in (
            chart_top_skills(),
            chart_skills_by_family(),
            chart_llm_trend(),
            chart_salary_box(),
            chart_cities(),
            chart_monthly_volume(),
            chart_remote_share(),
            chart_top_companies(),
        )
        if path is not None
    ]
    log.info("%d charts written to %s", len(written), config.CHARTS_DIR)
    return written
