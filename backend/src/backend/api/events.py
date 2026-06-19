"""Events router — read-only views over `http_events`."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.models import HttpEvent
from backend.schemas import HttpEventPublic, Pagination
from backend.auth import current_user

router = APIRouter(prefix="/events", tags=["events"], dependencies=[Depends(current_user)])


@router.get("")
async def list_events(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    service_id: uuid.UUID | None = None,
    client_ip: str | None = None,
    since: datetime | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    q = select(HttpEvent)
    count_q = select(func.count()).select_from(HttpEvent)

    if service_id is not None:
        q = q.where(HttpEvent.service_id == service_id)
        count_q = count_q.where(HttpEvent.service_id == service_id)
    if client_ip is not None:
        q = q.where(HttpEvent.client_ip == client_ip)
        count_q = count_q.where(HttpEvent.client_ip == client_ip)
    if since is not None:
        q = q.where(HttpEvent.ts >= since)
        count_q = count_q.where(HttpEvent.ts >= since)

    q = q.order_by(HttpEvent.ts.desc()).limit(limit).offset(offset)
    rows = (await session.execute(q)).scalars().all()
    total = (await session.execute(count_q)).scalar_one()
    return {
        "items": [HttpEventPublic.model_validate(r).model_dump() for r in rows],
        "pagination": Pagination(total=total, limit=limit, offset=offset).model_dump(),
    }


@router.get("/{event_id}")
async def get_event(
    event_id: int,
    session: AsyncSession = Depends(get_session),
) -> HttpEventPublic:
    row = await session.get(HttpEvent, event_id)
    if row is None:
        raise HTTPException(status_code=404, detail="event not found")
    return HttpEventPublic.model_validate(row)


@router.get("/summary/rate")
async def events_rate(
    minutes: int = Query(default=60, ge=1, le=1440),
    service_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Count events per minute for the last N minutes."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    # Bucket by minute via date_trunc.
    bucket = func.date_trunc("minute", HttpEvent.ts).label("bucket")
    q = select(bucket, func.count()).where(HttpEvent.ts >= since).group_by(bucket).order_by(bucket)
    if service_id is not None:
        q = q.where(HttpEvent.service_id == service_id)
    rows = (await session.execute(q)).all()
    return {
        "items": [{"ts": b.isoformat(), "count": c} for b, c in rows],
        "minutes": minutes,
    }
