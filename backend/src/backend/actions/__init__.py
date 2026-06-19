"""Top-level actions module — public entrypoints for the API and CLI.

Keeps the import graph clean: API routers depend on `backend.actions`, which
imports the loop-specific helpers.
"""

from backend.loops.action_dispatcher import enqueue_enforcement_for_block

__all__ = ["enqueue_enforcement_for_block"]
