"""Polite, cached HTTP layer shared by every collector.

Three responsibilities:

1. **Politeness** - one request per host at a time, at least
   ``MIN_REQUEST_DELAY`` seconds apart, with an honest User-Agent.
2. **Robots.txt** - every URL is checked against the host's robots.txt before
   it is requested; a disallowed URL is skipped and recorded, never fetched.
3. **Caching** - every response body is written to ``data/raw/<source>/`` with
   a timestamped filename and a row in ``data/raw/MANIFEST.jsonl``. A second
   run replays the cache, so the pipeline rebuilds offline.

The cache is the reason ``run_all.sh`` works with the network switched off.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import time
import urllib.robotparser
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from urllib.parse import urlsplit

import requests

from .config import (
    MAX_RETRIES,
    MIN_REQUEST_DELAY,
    RAW_DIR,
    REQUEST_TIMEOUT,
    USER_AGENT,
)


class BudgetExhausted(RuntimeError):
    """Raised when the collector's time budget for this run is used up."""


@dataclass
class FetchResult:
    """One cached response."""

    url: str
    source: str
    cache_path: Path
    content: bytes
    from_cache: bool
    status: int
    fetched_at: str

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.content.decode("utf-8"))


def _slug(url: str, limit: int = 80) -> str:
    """A filesystem-safe, collision-resistant name for a URL."""
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    cleaned = re.sub(r"^https?://", "", url)
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", cleaned).strip("-")[:limit]
    return f"{cleaned}-{digest}"


class Fetcher:
    """Cached, robots-respecting HTTP client."""

    def __init__(
        self,
        refresh: bool = False,
        delay: float = MIN_REQUEST_DELAY,
        budget_seconds: float | None = None,
        manifest_path: Path | None = None,
    ) -> None:
        self.refresh = refresh
        self.delay = delay
        self.budget_seconds = budget_seconds
        self.started = time.monotonic()
        self.manifest_path = manifest_path or (RAW_DIR / "MANIFEST.jsonl")
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en"})
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.stats = {"requests": 0, "cache_hits": 0, "skipped_robots": 0, "errors": 0}

    # -- budget ------------------------------------------------------------
    def check_budget(self) -> None:
        if self.budget_seconds is None:
            return
        if time.monotonic() - self.started > self.budget_seconds:
            raise BudgetExhausted(
                f"time budget of {self.budget_seconds:.0f}s used up; "
                "re-run the same command to continue from the cache"
            )

    # -- robots ------------------------------------------------------------
    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host in self._robots:
            return self._robots[host]
        parser = urllib.robotparser.RobotFileParser()
        parser.set_url(f"{host}/robots.txt")
        try:
            resp = requests.get(
                f"{host}/robots.txt",
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code == 200:
                parser.parse(resp.text.splitlines())
            else:
                parser = None
        except requests.RequestException:
            # If robots.txt cannot be read we treat the host as unrestricted,
            # which is the behaviour robots.txt itself specifies for 4xx/5xx.
            parser = None
        self._robots[host] = parser
        return parser

    def allowed(self, url: str) -> bool:
        parser = self._robots_for(url)
        if parser is None:
            return True
        return parser.can_fetch(USER_AGENT, url)

    # -- throttle ----------------------------------------------------------
    def _throttle(self, url: str) -> None:
        host = urlsplit(url).netloc
        last = self._last_hit.get(host)
        if last is not None:
            wait = self.delay - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
        self._last_hit[host] = time.monotonic()

    # -- manifest ----------------------------------------------------------
    def _record(self, row: dict) -> None:
        with self.manifest_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    # -- main entry point --------------------------------------------------
    def get(self, url: str, source: str, suffix: str = ".html", binary: bool = False) -> FetchResult:
        """Return a response body, from cache when possible.

        ``suffix`` names the cache file (``.html``, ``.json``, ``.xml``).
        HTML/XML bodies are gzipped on disk to keep the repository small.
        """
        self.check_budget()
        cache_dir = RAW_DIR / source
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = cache_dir / f"{_slug(url)}{suffix}.gz"
        plain_path = cache_dir / f"{_slug(url)}{suffix}"

        for candidate in (cache_path, plain_path):
            if candidate.exists() and not self.refresh:
                content = (
                    gzip.decompress(candidate.read_bytes())
                    if candidate.suffix == ".gz"
                    else candidate.read_bytes()
                )
                self.stats["cache_hits"] += 1
                return FetchResult(
                    url=url,
                    source=source,
                    cache_path=candidate,
                    content=content,
                    from_cache=True,
                    status=200,
                    fetched_at=datetime.fromtimestamp(
                        candidate.stat().st_mtime, tz=timezone.utc
                    ).isoformat(),
                )

        if not self.allowed(url):
            self.stats["skipped_robots"] += 1
            self._record(
                {
                    "source": source,
                    "url": url,
                    "status": "skipped_robots",
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            raise PermissionError(f"robots.txt disallows {url}")

        last_error: str | None = None
        for attempt in range(MAX_RETRIES + 1):
            self._throttle(url)
            self.stats["requests"] += 1
            try:
                resp = self.session.get(url, timeout=REQUEST_TIMEOUT)
            except requests.RequestException as exc:  # network hiccup
                last_error = str(exc)
                time.sleep(2 * (attempt + 1))
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
                time.sleep(3 * (attempt + 1))
                last_error = f"HTTP {resp.status_code}"
                continue
            content = resp.content
            self._record(
                {
                    "source": source,
                    "url": url,
                    "status": resp.status_code,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "bytes": len(content),
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "cache_path": str(cache_path.relative_to(RAW_DIR.parent.parent)),
                    "content_type": resp.headers.get("Content-Type", ""),
                }
            )
            if resp.status_code >= 400:
                self.stats["errors"] += 1
                raise requests.HTTPError(f"HTTP {resp.status_code} for {url}")
            if binary:
                cache_path.write_bytes(gzip.compress(content))
            else:
                cache_path.write_bytes(gzip.compress(content))
            return FetchResult(
                url=url,
                source=source,
                cache_path=cache_path,
                content=content,
                from_cache=False,
                status=resp.status_code,
                fetched_at=datetime.now(timezone.utc).isoformat(),
            )

        self.stats["errors"] += 1
        raise requests.RequestException(last_error or "request failed")

    def iter_manifest(self) -> Iterator[dict]:
        if not self.manifest_path.exists():
            return
        with self.manifest_path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    yield json.loads(line)
