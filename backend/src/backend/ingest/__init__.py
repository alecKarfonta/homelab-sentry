"""Ingest: nginx access-log parsers + position-aware tailer.

See docs/architecture.md §1 "Ingest workers".
"""

from backend.ingest.parsers import normalize_path, parse_line
from backend.ingest.tailer import FileTailer, Position, PositionTracker
from backend.ingest.worker import categorize_user_agent, run_ingest_workers

__all__ = [
    "FileTailer",
    "Position",
    "PositionTracker",
    "categorize_user_agent",
    "normalize_path",
    "parse_line",
    "run_ingest_workers",
]
