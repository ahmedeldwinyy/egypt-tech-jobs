"""Project-wide configuration: paths, politeness settings, and search terms.

Everything that a reviewer might want to change lives here or in
``config/search_terms.json`` rather than being scattered through the code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DB_DIR = PROJECT_ROOT / "db"
DB_PATH = DB_DIR / "jobs.sqlite"
QUERIES_DIR = PROJECT_ROOT / "queries"
RESULTS_DIR = PROJECT_ROOT / "results"
CHARTS_DIR = RESULTS_DIR / "charts"
REPORT_PATH = PROJECT_ROOT / "REPORT.md"

CONFIG_DIR = PROJECT_ROOT / "config"
SEARCH_TERMS_PATH = CONFIG_DIR / "search_terms.json"

# --- Politeness -------------------------------------------------------------
# A descriptive User-Agent with a contact URL is what a site owner would want
# from a crawler. We identify ourselves instead of pretending to be a browser.
USER_AGENT = (
    "Mozilla/5.0 (compatible; EgyptTechJobsBot/1.0; "
    "+https://github.com/ahmedeldwinyy/egypt-tech-jobs)"
)

# Minimum seconds between two requests to the same host. The brief asks for
# 1-2s; we use 1.6s so a full refresh takes minutes, not seconds.
MIN_REQUEST_DELAY = 1.2
REQUEST_TIMEOUT = 30
MAX_RETRIES = 2

# Sources that answered with a hard block (403) or whose robots.txt forbids
# crawling are recorded here so the README and the run report can state why
# they are missing. Never bypass these.
BLOCKED_SOURCES = {
    "wuzzuf.net": "HTTP 403 (Cloudflare) on every search page; robots.txt also carries "
    "AI/content-use restrictions. Dropped, not bypassed.",
    "bayt.com": "HTTP 403 on the Egypt jobs listing. Dropped, not bypassed.",
    "eg.indeed.com": "HTTP 403 (bot wall) on search pages. Dropped, not bypassed.",
    "linkedin.com": "robots.txt disallows /jobs-guest/ and /jobs/view/, the only "
    "public job-list endpoints. Dropped, not bypassed.",
    "glassdoor.com": "HTTP 403 on Egypt listing pages. Dropped, not bypassed.",
    "gulftalent.com": "HTTP 403 on Egypt listing pages. Dropped, not bypassed.",
    "jobzella.com": "Listings are rendered client-side; the server HTML contains no "
    "postings and there is no public feed. Dropped.",
}


@dataclass(frozen=True)
class SearchTerms:
    """Parsed contents of ``config/search_terms.json``."""

    egypt_queries: list[dict]
    city_probe_queries: list[dict]
    remote_probe_queries: list[dict]
    remote_boards: dict
    remote_pagination: dict
    hn_queries: dict
    fx_url: str

    @classmethod
    def load(cls, path: Path = SEARCH_TERMS_PATH) -> "SearchTerms":
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            egypt_queries=raw["egypt_queries"],
            city_probe_queries=raw["city_probe_queries"],
            remote_probe_queries=raw["remote_probe_queries"],
            remote_boards=raw["remote_boards"],
            remote_pagination=raw.get("remote_pagination", {}),
            hn_queries=raw["hn_queries"],
            fx_url=raw["fx_url"],
        )


# Fallback FX rates (units of currency per 1 USD). Used only when the live FX
# request fails; the live rates are cached in data/raw and take precedence.
FALLBACK_FX_PER_USD = {
    "USD": 1.0,
    "EGP": 48.6,
    "EUR": 0.92,
    "GBP": 0.78,
    "AED": 3.67,
    "SAR": 3.75,
    "CAD": 1.37,
    "INR": 84.0,
    "PLN": 4.0,
    "PHP": 58.0,
}

# Share of postings that must carry a parsable salary before salary analysis is
# described as representative in the report.
SALARY_COVERAGE_WARNING_THRESHOLD = 0.20


def ensure_dirs() -> None:
    """Create every output directory the pipeline writes to."""
    for path in (RAW_DIR, PROCESSED_DIR, DB_DIR, RESULTS_DIR, CHARTS_DIR):
        path.mkdir(parents=True, exist_ok=True)
