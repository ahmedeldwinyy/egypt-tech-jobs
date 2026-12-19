"""Command-line entry point: one subcommand per pipeline stage.

    python -m egypt_jobs.cli collect --budget 90
    python -m egypt_jobs.cli clean
    python -m egypt_jobs.cli load
    python -m egypt_jobs.cli analyze
    python -m egypt_jobs.cli charts
    python -m egypt_jobs.cli report
    python -m egypt_jobs.cli all

``collect`` accepts a time budget so a rate-limited scrape can be run in
resumable chunks: it stops cleanly and the next invocation continues from the
cached search pages.
"""

from __future__ import annotations

import argparse
import logging
import sys

from . import analyze, charts, collect, db, normalize, report


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(levelname)-7s %(name)s: %(message)s",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="egypt_jobs",
        description="Egyptian tech job market pipeline",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="log every step")
    sub = parser.add_subparsers(dest="command", required=True)

    p_collect = sub.add_parser("collect", help="run the collectors")
    p_collect.add_argument("--refresh", action="store_true", help="ignore the cache and refetch")
    p_collect.add_argument("--budget", type=float, default=None,
                           help="stop after N seconds (resumable)")
    p_collect.add_argument("--sources", default="talent,remote,hn",
                           help="comma-separated subset of talent,remote,hn")

    for name, help_text in (
        ("clean", "clean raw records into data/processed"),
        ("load", "load processed CSVs into SQLite"),
        ("analyze", "run every SQL query into results/"),
        ("charts", "render charts into results/charts"),
        ("report", "write REPORT.md"),
    ):
        sub.add_parser(name, help=help_text)

    p_all = sub.add_parser("all", help="clean, load, analyse, chart, report")
    p_all.add_argument("--refresh", action="store_true", help="also re-run collection")
    p_all.add_argument("--budget", type=float, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _configure_logging(args.verbose)

    if args.command == "collect":
        sources = tuple(part.strip() for part in args.sources.split(",") if part.strip())
        summary = collect.run(refresh=args.refresh, budget_seconds=args.budget, sources=sources)
        print("collected:", summary["stored_counts"])
        return 0

    if args.command == "clean":
        print("cleaning report:", normalize.run())
        return 0

    if args.command == "load":
        print("loaded:", db.load())
        return 0

    if args.command == "analyze":
        findings = analyze.run()
        print(f"findings keys: {', '.join(sorted(findings))}")
        return 0

    if args.command == "charts":
        print("charts:", [path.name for path in charts.run()])
        return 0

    if args.command == "report":
        print("report:", report.run())
        return 0

    if args.command == "all":
        if args.refresh:
            collect.run(refresh=True, budget_seconds=args.budget)
        normalize.run()
        db.load()
        analyze.run()
        charts.run()
        report.run()
        print("pipeline complete: db/jobs.sqlite, results/, REPORT.md")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
