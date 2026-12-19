"""Collector for talent.com's Egypt job search (server-rendered HTML).

Why this source: it is the largest Egypt-facing aggregator whose result pages
are readable without login and whose robots.txt permits crawling ``/jobs`` and
``/view``. Postings come from employer ATS feeds, so company names and dates are
the employer's own.

Every request goes through :class:`egypt_jobs.fetcher.Fetcher`, which checks
robots.txt, waits ~1.6s between hits on the same host and caches the raw page.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from ..fetcher import BudgetExhausted, Fetcher
from ..store import PostingStore, RawPosting

log = logging.getLogger(__name__)

BASE = "https://eg.talent.com"
SEARCH_URL = BASE + "/en/jobs?k={query}&l={location}&p={page}"

# The CSS class names carry a build hash (JobCard_title__X32Qk). Match on the
# stable prefix so a deploy that changes the hash does not break the parser.
_TITLE = "JobCard_title__"
_COMPANY = "JobCard_company__"
_LOCATION = "JobCard_location__"
_SNIPPET = "JobCard_snippet__"
_DESC = "styles_jobDescriptionContainer__"
_JOBLOC = "styles_jobLocation__"


def _find(node: BeautifulSoup, prefix: str):
    for element in node.find_all(True):
        classes = element.get("class") or []
        if any(cls.startswith(prefix) for cls in classes):
            return element
    return None


def _text(node: BeautifulSoup, prefix: str) -> str | None:
    element = _find(node, prefix)
    if element is None:
        return None
    value = element.get_text(" ", strip=True)
    return value or None


def parse_search_page(html: str, source_query: str) -> list[RawPosting]:
    """Extract postings from one search-results page."""
    soup = BeautifulSoup(html, "html.parser")
    postings: list[RawPosting] = []
    for article in soup.find_all("article"):
        title = _text(article, _TITLE)
        link = article.find("a", href=re.compile(r"/view\?id=\d+"))
        if not title or link is None:
            continue
        match = re.search(r"id=(\d+)", link["href"])
        if match is None:
            continue
        job_id = match.group(1)
        time_el = article.find("time")
        posted_date = None
        posted_raw = None
        if time_el is not None:
            posted_raw = time_el.get_text(" ", strip=True)
            raw_dt = time_el.get("datetime")
            if raw_dt:
                try:
                    posted_date = (
                        datetime.fromisoformat(raw_dt.replace("Z", "+00:00"))
                        .astimezone(timezone.utc)
                        .date()
                        .isoformat()
                    )
                except ValueError:
                    posted_date = None
        postings.append(
            RawPosting(
                source="talent_eg",
                source_job_id=job_id,
                url=f"{BASE}/en/view?id={job_id}",
                title=title,
                company=_text(article, _COMPANY),
                location_raw=_text(article, _LOCATION),
                description=_text(article, _SNIPPET),
                posted_raw=posted_raw,
                posted_date=posted_date,
                source_query=source_query,
            )
        )
    return postings


def parse_detail_page(html: str) -> dict:
    """Pull the full description, location line and job type from a detail page."""
    soup = BeautifulSoup(html, "html.parser")
    description = _text(soup, _DESC)
    location = _text(soup, _JOBLOC)
    employment = None
    body_text = soup.get_text(" ", strip=True)
    for candidate in (
        "Full-time",
        "Part-time",
        "Contract",
        "Temporary",
        "Internship",
        "Freelance",
    ):
        if candidate.lower() in body_text.lower():
            employment = candidate
            break
    return {
        "description": description,
        "location_raw": location,
        "employment_type": employment,
    }


def collect(
    fetcher: Fetcher,
    store: PostingStore,
    queries: list[dict],
    with_details: bool = True,
) -> dict:
    """Run the Egypt search queries and store every posting found.

    Returns a small stats dict for the run log. ``BudgetExhausted`` is caught so
    a long collection can be resumed by re-running the command.
    """
    stats = {"list_pages": 0, "found": 0, "new": 0, "details": 0, "budget_hit": False}
    discovered: set[str] = set()

    def enrich(posting: RawPosting) -> None:
        """Fetch the detail page and merge description/location/job type."""
        if not with_details:
            return
        try:
            detail = fetcher.get(posting.url, source="talent_eg_detail", suffix=".html")
        except BudgetExhausted:
            raise
        except Exception as exc:  # noqa: BLE001 - keep the posting even without its detail page
            log.warning("detail page failed (%s): %s", posting.url, exc)
            return
        parsed = parse_detail_page(detail.text)
        if parsed["description"]:
            posting.description = parsed["description"]
        if parsed["location_raw"]:
            posting.location_raw = parsed["location_raw"]
        posting.employment_type = parsed["employment_type"]
        stats["details"] += 1

    try:
        for spec in queries:
            query, location, pages = spec["q"], spec["location"], int(spec["pages"])
            label = f"{query} | {location}"
            for page in range(1, pages + 1):
                url = SEARCH_URL.format(
                    query=query.replace(" ", "+"), location=location.replace(" ", "+"), page=page
                )
                try:
                    result = fetcher.get(url, source="talent_eg", suffix=".html")
                except BudgetExhausted:
                    raise
                except PermissionError:
                    log.warning("robots.txt disallows %s", url)
                    break
                except Exception as exc:  # noqa: BLE001 - a dead page must not stop the run
                    log.warning("search page failed (%s): %s", url, exc)
                    break
                page_postings = parse_search_page(result.text, label)
                stats["list_pages"] += 1
                if not page_postings:
                    break  # past the end of the result set for this query
                new_on_page = 0
                for posting in page_postings:
                    stats["found"] += 1
                    if posting.source_job_id in discovered or posting in store:
                        continue
                    discovered.add(posting.source_job_id)
                    new_on_page += 1
                    # Store as soon as one posting is complete, so a run that
                    # hits its time budget leaves a consistent store. The next
                    # run resumes from the cached search pages.
                    enrich(posting)
                    if store.add(posting):
                        stats["new"] += 1
                if new_on_page == 0:
                    break  # the query is exhausted; later pages repeat results
            log.info(
                "query done: %s (%d discovered, %d stored)", label, len(discovered), len(store)
            )
    except BudgetExhausted:
        stats["budget_hit"] = True
        log.info("time budget reached; %d postings stored so far", len(store))
    return stats
