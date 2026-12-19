"""Collector for Hacker News "Ask HN: Who is hiring?" threads.

HN's public Algolia search API exposes the monthly hiring threads and their
comments. We keep only comments whose text mentions Egypt, Cairo or Alexandria,
which is the smallest but most explicit signal that a role is open to someone
based in Egypt. The first line of an HN hiring comment conventionally carries
"Company | Role | Location | Remote | ..." so it is parsed into fields.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from ..fetcher import Fetcher
from ..store import RawPosting

log = logging.getLogger(__name__)

EGYPT_RE = re.compile(r"\b(egypt|egyptian|cairo|alexandria|giza)\b", re.IGNORECASE)


def _clean(html: str) -> str:
    return BeautifulSoup(html or "", "html.parser").get_text("\n", strip=True)


def parse_comment(hit: dict) -> RawPosting | None:
    """Turn one Algolia comment hit into a posting, or None if not Egypt-related."""
    text = _clean(hit.get("comment_text") or "")
    if not text or not EGYPT_RE.search(text):
        return None
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    parts = [part.strip() for part in first_line.split("|")]
    company = parts[0] if parts else None
    title = parts[1] if len(parts) > 1 else first_line
    location = next((part for part in parts if EGYPT_RE.search(part)), None)
    created = hit.get("created_at")
    posted_date = None
    if created:
        try:
            posted_date = (
                datetime.fromisoformat(created.replace("Z", "+00:00"))
                .astimezone(timezone.utc)
                .date()
                .isoformat()
            )
        except ValueError:
            posted_date = None
    return RawPosting(
        source="hn_whoishiring",
        source_job_id=str(hit.get("objectID")),
        url=f"https://news.ycombinator.com/item?id={hit.get('objectID')}",
        title=(title or "Unknown role")[:200],
        company=company,
        location_raw=location or "Egypt",
        description=text,
        posted_raw=created,
        posted_date=posted_date,
        extra={"story_id": hit.get("story_id"), "remote_scope": "egypt"},
    )


def collect(fetcher: Fetcher, queries: dict, months: int = 6) -> dict:
    """Fetch recent monthly threads and their Egypt-mentioning comments."""
    stats = {"threads": 0, "comments_seen": 0, "kept": 0}
    postings: list[RawPosting] = []
    try:
        stories = fetcher.get(queries["story_search"], source="hn_whoishiring", suffix=".json").json()
    except Exception as exc:  # noqa: BLE001
        log.warning("HN story search failed: %s", exc)
        return {"postings": postings, "stats": stats}

    cutoff = datetime.now(timezone.utc).timestamp() - months * 31 * 86400
    thread_ids = []
    for hit in stories.get("hits", []):
        created = hit.get("created_at_i") or 0
        if created and created < cutoff:
            continue
        if "who is hiring" not in (hit.get("title") or "").lower():
            continue
        thread_ids.append(str(hit["objectID"]))
    stats["threads"] = len(thread_ids)

    for story_id in thread_ids:
        url = queries["comment_search"].format(story_id=story_id)
        try:
            payload = fetcher.get(url, source="hn_whoishiring", suffix=".json").json()
        except Exception as exc:  # noqa: BLE001
            log.warning("HN comments failed for story %s: %s", story_id, exc)
            continue
        hits = payload.get("hits", [])
        stats["comments_seen"] += len(hits)
        for hit in hits:
            posting = parse_comment(hit)
            if posting is not None:
                postings.append(posting)
                stats["kept"] += 1
    log.info("HN: %d threads, %d comments matched Egypt", stats["threads"], stats["kept"])
    return {"postings": postings, "stats": stats}
