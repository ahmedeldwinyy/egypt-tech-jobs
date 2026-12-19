"""Collectors for remote-first job boards whose public JSON/RSS feeds are open.

Each board states where a candidate may live (``candidate_required_location``,
``locationRestrictions``, ``jobGeo``, ``region``). We keep only postings whose
stated location includes Egypt, or a wider region that contains Egypt
(Worldwide / Anywhere / EMEA / MENA / Middle East / Africa), or that states no
restriction at all. Everything else is dropped and counted, so the funnel is
visible rather than implied.

Licences and attribution requirements are recorded in the README; Remote OK's
API terms require a link back to the listing, which every stored row keeps.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from ..fetcher import Fetcher
from ..store import RawPosting

log = logging.getLogger(__name__)

WORLDWIDE = ("worldwide", "anywhere", "global", "all countries", "any location", "remote")
REGIONS_OK = ("emea", "mena", "middle east", "africa", "arab", "gcc")
REGIONS_BLOCKED = (
    "usa",
    "united states",
    "us only",
    "canada",
    "americas",
    "latam",
    "latin america",
    "europe",
    "eu only",
    "asia",
    "india",
    "philippines",
    "australia",
    "uk only",
    "united kingdom",
)


def classify_remote_scope(text: str | None) -> str:
    """Classify a location-restriction string into a scope label.

    Returns one of: ``egypt``, ``worldwide``, ``emea``, ``mena``, ``africa``,
    ``unspecified``, or ``ineligible``.
    """
    if text is None:
        return "unspecified"
    value = str(text).lower()
    if not value.strip() or value.strip() in {"[]", "none", "null"}:
        return "unspecified"
    if "egypt" in value or "cairo" in value:
        return "egypt"
    if any(token in value for token in WORLDWIDE):
        return "worldwide"
    for token, label in (("emea", "emea"), ("mena", "mena"), ("middle east", "mena"), ("africa", "africa")):
        if token in value:
            return label
    if any(token in value for token in REGIONS_BLOCKED):
        return "ineligible"
    return "ineligible"


def html_to_text(html: str | None) -> str | None:
    if not html:
        return None
    text = BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
    return re.sub(r"\n{3,}", "\n\n", text) or None


def _iso_date(value) -> str | None:
    """Best-effort ISO date from the several formats these feeds use."""
    if value is None:
        return None
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
        return datetime.fromtimestamp(int(value), tz=timezone.utc).date().isoformat()
    text = str(value).strip()
    for parser in (
        lambda t: datetime.fromisoformat(t.replace("Z", "+00:00")),
        parsedate_to_datetime,
    ):
        try:
            parsed = parser(text)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc).date().isoformat()
        except (ValueError, TypeError):
            continue
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    return match.group(0) if match else None


def _tags(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    try:
        parsed = json.loads(str(value).replace("'", '"'))
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    except (json.JSONDecodeError, ValueError):
        pass
    return [part.strip() for part in str(value).split(",") if part.strip()]


def parse_remotive(payload: dict) -> list[RawPosting]:
    postings = []
    for job in payload.get("jobs", []):
        location = job.get("candidate_required_location")
        postings.append(
            RawPosting(
                source="remotive",
                source_job_id=str(job.get("id")),
                url=job.get("url") or "",
                title=job.get("title") or "",
                company=job.get("company_name"),
                location_raw=location,
                description=html_to_text(job.get("description")),
                posted_raw=job.get("publication_date"),
                posted_date=_iso_date(job.get("publication_date")),
                employment_type=job.get("job_type"),
                salary_raw=job.get("salary") or None,
                extra={
                    "category": job.get("category"),
                    "tags": _tags(job.get("tags")),
                    "remote_scope": classify_remote_scope(location),
                },
            )
        )
    return postings


def parse_remoteok(payload: list) -> list[RawPosting]:
    postings = []
    for job in payload:
        if not isinstance(job, dict) or "position" not in job:
            continue  # the first element of the feed is a legal notice
        location = job.get("location")
        salary_min, salary_max = job.get("salary_min"), job.get("salary_max")
        salary_raw = None
        if salary_min and str(salary_min) != "0":
            salary_raw = f"USD {salary_min}-{salary_max}" if salary_max else f"USD {salary_min}+"
        postings.append(
            RawPosting(
                source="remoteok",
                source_job_id=str(job.get("id")),
                url=job.get("url") or "",
                title=job.get("position") or "",
                company=job.get("company"),
                location_raw=location,
                description=html_to_text(job.get("description")),
                posted_raw=job.get("date"),
                posted_date=_iso_date(job.get("date")),
                salary_raw=salary_raw,
                extra={"tags": _tags(job.get("tags")), "remote_scope": classify_remote_scope(location)},
            )
        )
    return postings


def parse_himalayas(payload: dict) -> list[RawPosting]:
    postings = []
    for job in payload.get("jobs", []):
        restrictions = job.get("locationRestrictions")
        location = ", ".join(_tags(restrictions)) if restrictions else None
        salary_raw = None
        if job.get("minSalary") and job.get("currency"):
            salary_raw = (
                f"{job.get('currency')} {job.get('minSalary')}-{job.get('maxSalary')} "
                f"per {job.get('salaryPeriod')}"
            )
        postings.append(
            RawPosting(
                source="himalayas",
                source_job_id=str(job.get("guid") or job.get("applicationLink")),
                url=job.get("applicationLink") or job.get("guid") or "",
                title=job.get("title") or "",
                company=job.get("companyName"),
                location_raw=location,
                description=html_to_text(job.get("description")),
                posted_raw=str(job.get("pubDate")),
                posted_date=_iso_date(job.get("pubDate")),
                employment_type=job.get("employmentType"),
                salary_raw=salary_raw,
                extra={
                    "categories": _tags(job.get("parentCategories")),
                    "seniority": _tags(job.get("seniority")),
                    "remote_scope": classify_remote_scope(location),
                },
            )
        )
    return postings


def parse_jobicy(payload: dict) -> list[RawPosting]:
    postings = []
    for job in payload.get("jobs", []):
        location = job.get("jobGeo")
        salary_raw = None
        if job.get("salaryMin") and job.get("salaryCurrency"):
            salary_raw = (
                f"{job.get('salaryCurrency')} {job.get('salaryMin')}-{job.get('salaryMax')} "
                f"per {job.get('salaryPeriod')}"
            )
        postings.append(
            RawPosting(
                source="jobicy",
                source_job_id=str(job.get("id")),
                url=job.get("url") or "",
                title=job.get("jobTitle") or "",
                company=job.get("companyName"),
                location_raw=location,
                description=html_to_text(job.get("jobDescription")),
                posted_raw=job.get("pubDate"),
                posted_date=_iso_date(job.get("pubDate")),
                employment_type=", ".join(_tags(job.get("jobType"))) or None,
                salary_raw=salary_raw,
                extra={
                    "industry": _tags(job.get("jobIndustry")),
                    "seniority": job.get("jobLevel"),
                    "remote_scope": classify_remote_scope(location),
                },
            )
        )
    return postings


def parse_workingnomads(payload) -> list[RawPosting]:
    jobs = payload.get("jobs", payload) if isinstance(payload, dict) else payload
    postings = []
    for job in jobs:
        if not isinstance(job, dict):
            continue
        location = job.get("location")
        postings.append(
            RawPosting(
                source="workingnomads",
                source_job_id=str(job.get("url") or job.get("title")),
                url=job.get("url") or "",
                title=job.get("title") or "",
                company=job.get("company_name") or job.get("company"),
                location_raw=location,
                description=html_to_text(job.get("description")),
                posted_raw=str(job.get("pub_date")),
                posted_date=_iso_date(job.get("pub_date")),
                employment_type=job.get("job_type"),
                extra={"tags": _tags(job.get("tags")), "remote_scope": classify_remote_scope(location)},
            )
        )
    return postings


def parse_weworkremotely(xml_text: str) -> list[RawPosting]:
    root = ElementTree.fromstring(xml_text)
    postings = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        company, _, role = title.partition(":")
        region = (item.findtext("region") or "").strip()
        link = (item.findtext("link") or "").strip()
        postings.append(
            RawPosting(
                source="weworkremotely",
                source_job_id=link or title,
                url=link,
                title=role.strip() or title,
                company=company.strip() or None,
                location_raw=region or None,
                description=html_to_text(item.findtext("description")),
                posted_raw=item.findtext("pubDate"),
                posted_date=_iso_date(item.findtext("pubDate")),
                extra={
                    "category": item.findtext("category"),
                    "remote_scope": classify_remote_scope(region),
                },
            )
        )
    return postings


PARSERS = {
    "remotive": ("json", parse_remotive),
    "remoteok": ("json", parse_remoteok),
    "himalayas": ("json", parse_himalayas),
    "jobicy": ("json", parse_jobicy),
    "workingnomads": ("json", parse_workingnomads),
    "weworkremotely": ("xml", parse_weworkremotely),
}


def collect(
    fetcher: Fetcher,
    boards: dict[str, list[str]],
    pagination: dict[str, int] | None = None,
    cap_per_source: int = 250,
) -> dict:
    """Fetch every remote board and return the postings open to Egypt.

    Boards whose feed is cursor-paginated (Himalayas, Jobicy) are walked up to
    ``pagination[name]`` pages, following the ``nextCursor`` the feed returns.
    """
    pagination = pagination or {}
    kept: list[RawPosting] = []
    funnel: dict[str, dict] = {}

    for name, urls in boards.items():
        if name not in PARSERS:
            continue
        kind, parser = PARSERS[name]
        suffix = ".json" if kind == "json" else ".xml"
        pages = max(len(urls), int(pagination.get(name, 1)))
        postings: list[RawPosting] = []
        errors: list[str] = []
        cursor: str | None = None
        for page in range(pages):
            url = urls[page] if page < len(urls) else urls[0]
            if cursor:
                url = f"{url}{'&' if '?' in url else '?'}cursor={cursor}"
            try:
                result = fetcher.get(url, source=name, suffix=suffix)
                payload = result.json() if kind == "json" else result.text
            except Exception as exc:  # noqa: BLE001 - one dead page must not stop the board
                errors.append(f"{url}: {exc}")
                break
            page_postings = parser(payload)
            if not page_postings:
                break
            postings.extend(page_postings)
            next_cursor = payload.get("nextCursor") if isinstance(payload, dict) else None
            if next_cursor and next_cursor != cursor:
                cursor = next_cursor
            elif page + 1 >= len(urls):
                break  # no cursor to follow and no further feeds to read

        eligible = [
            posting
            for posting in postings
            if posting.extra.get("remote_scope")
            in {"worldwide", "emea", "mena", "africa", "egypt", "unspecified"}
        ]
        # Deduplicate inside a board (feeds repeat rows across category pages).
        unique: dict[str, RawPosting] = {}
        for posting in eligible:
            unique.setdefault(posting.source_job_id, posting)
        ordered = sorted(unique.values(), key=lambda p: p.posted_date or "", reverse=True)
        ordered = ordered[:cap_per_source]
        funnel[name] = {
            "fetched": len(postings),
            "eligible_for_egypt": len(unique),
            "kept": len(ordered),
            "pages_requested": pages,
            "errors": errors,
        }
        kept.extend(ordered)
        log.info(
            "%s: %d rows fetched, %d open to Egypt", name, len(postings), len(unique)
        )
    return {"postings": kept, "funnel": funnel}
