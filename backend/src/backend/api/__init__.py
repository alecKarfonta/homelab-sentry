"""FastAPI routers — auth, events, signals, blocks, services, rules, alerts,
audit, overview, health.

All write endpoints require an admin user (JWT bearer). Read endpoints require
an authenticated user (any role).
"""

from __future__ import annotations

from .aggregate import router as aggregate_router
from .alerts import router as alerts_router
from .audit import router as audit_router
from .auth import router as auth_router
from .blocks import router as blocks_router
from .events import router as events_router
from .health import router as health_router
from .rules import router as rules_router
from .scans import router as scans_router
from .services import router as services_router
from .signals import router as signals_router

__all__ = [
    "aggregate_router",
    "alerts_router",
    "audit_router",
    "auth_router",
    "blocks_router",
    "events_router",
    "health_router",
    "rules_router",
    "scans_router",
    "services_router",
    "signals_router",
]
