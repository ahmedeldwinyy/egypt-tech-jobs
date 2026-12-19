"""The single record shape every collector produces, plus the JSONL store."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class RawPosting:
    """One posting exactly as a collector found it, before any cleaning.

    Collectors fill in only what the source actually exposes. Anything they do
    not know stays ``None``; cleaning is not allowed to invent it.
    """

    source: str
    source_job_id: str
    url: str
    title: str
    company: str | None = None
    location_raw: str | None = None
    description: str | None = None
    posted_raw: str | None = None
    posted_date: str | None = None
    employment_type: str | None = None
    salary_raw: str | None = None
    source_query: str | None = None
    extra: dict = field(default_factory=dict)

    def key(self) -> tuple[str, str]:
        return (self.source, self.source_job_id)


class PostingStore:
    """Append-only JSONL store, one file per collector.

    Appending as we go is what makes a rate-limited collection resumable: a run
    that hits its time budget keeps everything it already fetched, and the next
    run skips those IDs.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seen: set[tuple[str, str]] = set()
        for row in self.read():
            self._seen.add((row["source"], row["source_job_id"]))

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        rows: list[dict] = []
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def __contains__(self, posting: RawPosting) -> bool:
        return posting.key() in self._seen

    def __len__(self) -> int:
        return len(self._seen)

    def add(self, posting: RawPosting) -> bool:
        """Append a posting; return False when it was already stored."""
        if posting.key() in self._seen:
            return False
        self._seen.add(posting.key())
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(posting), ensure_ascii=False) + "\n")
        return True

    def replace_all(self, postings: list[RawPosting]) -> None:
        self.path.write_text("", encoding="utf-8")
        self._seen.clear()
        for posting in postings:
            self.add(posting)
