"""Health endpoints. `/healthz` is a basic liveness probe; `/healthz/ready`
checks DB + Redis connectivity plus ingest heartbeat (when wired)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.auth import current_user
from backend.config import get_settings
from backend.db import get_engine
from backend.redis_client import get_redis
from backend.schemas import HealthResponse, SystemInfoResponse

router = APIRouter(tags=["health"])


@router.get("/healthz", response_model=HealthResponse)
async def healthz() -> HealthResponse:
    db_ok = True
    redis_ok = True
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    try:
        await get_redis().ping()
    except Exception:
        redis_ok = False

    status_str = "ok" if (db_ok and redis_ok) else "degraded"
    if not db_ok:
        status_str = "down"
    return HealthResponse(status=status_str, database=db_ok, redis=redis_ok)


@router.get("/healthz/ready")
async def readiness() -> JSONResponse:
    # Cheap check: basic liveness (DB ping). v2 will add ingest heartbeat requirement.
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ready"})
    except Exception as e:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not ready", "error": str(e)},
        )


@router.get(
    "/system/info",
    response_model=SystemInfoResponse,
    dependencies=[Depends(current_user)],
)
async def system_info() -> SystemInfoResponse:
    """Return non-secret system config the UI needs (allowlist networks, etc.).

    The allowlist drives the split between 'external attackers' and
    'internal / allowlisted' on the Attackers page. Networks are returned as
    CIDR strings; the frontend does pure-string matching against the IP's
    prefix (with a small helper) — full CIDR math stays server-side via
    `is_allowlisted`, but we don't want a round-trip per row.
    """
    settings = get_settings()
    return SystemInfoResponse(
        allowlist_networks=[str(n) for n in settings.allowlist_networks],
        retention_days=settings.event_retention_days,
        block_default_ttl_hours=settings.block_default_ttl_hours,
    )
