"""Egyptian Tech Job Market Intelligence - a reproducible data pipeline.

Stages: collect -> clean -> load -> analyse -> charts -> report.
Each stage is a module with a single public entry point, wired together by
``egypt_jobs.cli`` and by ``run_all.sh`` at the repository root.
"""

__version__ = "1.0.0"
