"""Stage 1 - collection.

Runs every collector, keeps an append-only store per source family so a run can
be resumed, fetches the FX table used later for salary conversion, and writes
``data/raw/collection_summary.json`` describing what happened (including the
sources that refused us).
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .fetcher import Fetcher
from .sources import hn_hiring, remote_boards, talent_eg
from .store import PostingStore, RawPosting

log = logging.getLogger(__name__)

COLLECTED_DIR = config.RAW_DIR / "collected"
TALENT_STORE = COLLECTED_DIR / "talent_eg.jsonl"
REMOTE_STORE = COLLECTED_DIR / "remote_boards.jsonl"
HN_STORE = COLLECTED_DIR / "hn_whoishiring.jsonl"
SUMMARY_PATH = config.RAW_DIR / "collection_summary.json"
FX_PATH = config.RAW_DIR / "fx" / "rates.json"


def _save_fx(fetcher: Fetcher, url: str) -> dict:
    """Fetch and store the USD-based FX table used for salary normalisation."""
    try:
        payload = fetcher.get(url, source="fx", suffix=".json").json()
        rates = payload.get("rates", {})
        table = {
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "base": payload.get("base_code", "USD"),
            "source": url,
            "rates": rates,
        }
        FX_PATH.parent.mkdir(parents=True, exist_ok=True)
        FX_PATH.write_text(json.dumps(table, indent=2), encoding="utf-8")
        log.info("FX rates saved (%d currencies)", len(rates))
        return table
    except Exception as exc:  # noqa: BLE001 - fall back to the documented constants
        log.warning("FX fetch failed, falling back to constants: %s", exc)
        table = {
            "fetched_at": None,
            "base": "USD",
            "source": "fallback constants in src/egypt_jobs/config.py",
            "rates": dict(config.FALLBACK_FX_PER_USD),
        }
        FX_PATH.parent.mkdir(parents=True, exist_ok=True)
        FX_PATH.write_text(json.dumps(table, indent=2), encoding="utf-8")
        return table


def run(
    refresh: bool = False,
    budget_seconds: float | None = None,
    sources: tuple[str, ...] = ("talent", "remote", "hn"),
) -> dict:
    """Collect from the requested source families and return a summary dict."""
    config.ensure_dirs()
    terms = config.SearchTerms.load()
    fetcher = Fetcher(refresh=refresh, budget_seconds=budget_seconds)
    summary: dict = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "refresh": refresh,
        "budget_seconds": budget_seconds,
        "sources": {},
        "blocked_sources": config.BLOCKED_SOURCES,
    }

    # Cheap sources first: the FX table, the six remote feeds and HN cost a few
    # dozen requests, while the Egypt scrape is the long pole. Ordering them this
    # way means a run that hits its time budget still finishes the cheap stages.
    summary["fx"] = _save_fx(fetcher, terms.fx_url)

    if "remote" in sources:
        store = PostingStore(REMOTE_STORE)
        result = remote_boards.collect(
            fetcher, terms.remote_boards, terms.remote_pagination
        )
        added = sum(1 for posting in result["postings"] if store.add(posting))
        summary["sources"]["remote_boards"] = {
            "funnel": result["funnel"],
            "stored_total": len(store),
            "added_this_run": added,
        }

    if "hn" in sources:
        store = PostingStore(HN_STORE)
        result = hn_hiring.collect(fetcher, terms.hn_queries)
        added = sum(1 for posting in result["postings"] if store.add(posting))
        summary["sources"]["hn_whoishiring"] = {
            **result["stats"],
            "stored_total": len(store),
            "added_this_run": added,
        }

    if "talent" in sources:
        store = PostingStore(TALENT_STORE)
        queries = terms.egypt_queries + terms.city_probe_queries + terms.remote_probe_queries
        stats = talent_eg.collect(fetcher, store, queries)
        stats["stored_total"] = len(store)
        summary["sources"]["talent_eg"] = stats

    summary["http_stats"] = fetcher.stats

    counts = {}
    for name, path in (
        ("talent_eg", TALENT_STORE),
        ("remote_boards", REMOTE_STORE),
        ("hn_whoishiring", HN_STORE),
    ):
        counts[name] = len(PostingStore(path))
    summary["stored_counts"] = counts

    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    log.info("collection summary: %s", counts)
    return summary


def load_raw_postings() -> list[RawPosting]:
    """Read every stored posting back as ``RawPosting`` objects."""
    postings: list[RawPosting] = []
    for path in (TALENT_STORE, REMOTE_STORE, HN_STORE):
        for row in PostingStore(path).read():
            extra = row.pop("extra", {}) or {}
            postings.append(RawPosting(**row, extra=extra))
    return postings
