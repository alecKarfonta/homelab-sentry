"""Dispatcher re-export (kept as a separate path for clarity)."""

from backend.actions import enqueue_enforcement_for_block

__all__ = ["enqueue_enforcement_for_block"]
