"""Signals router."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import current_user
from backend.db import get_session
from backend.models import Signal
from backend.schemas import Pagination, SignalPublic

router = APIRouter(prefix="/signals", tags=["signals"], dependencies=[Depends(current_user)])


@router.get("")
async def list_signals(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    severity: list[str] | None = Query(default=None),
    service_id: uuid.UUID | None = None,
    rule_id: uuid.UUID | None = None,
    client_ip: str | None = None,
    since: datetime | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    q = select(Signal)
    count_q = select(func.count()).select_from(Signal)
    if severity:
        q = q.where(Signal.severity.in_(severity))
        count_q = count_q.where(Signal.severity.in_(severity))
    if service_id is not None:
        q = q.where(Signal.service_id == service_id)
        count_q = count_q.where(Signal.service_id == service_id)
    if rule_id is not None:
        q = q.where(Signal.rule_id == rule_id)
        count_q = count_q.where(Signal.rule_id == rule_id)
    if client_ip is not None:
        q = q.where(Signal.client_ip == client_ip)
        count_q = count_q.where(Signal.client_ip == client_ip)
    if since is not None:
        q = q.where(Signal.ts >= since)
        count_q = count_q.where(Signal.ts >= since)

    q = q.order_by(Signal.ts.desc()).limit(limit).offset(offset)
    rows = (await session.execute(q)).scalars().all()
    total = (await session.execute(count_q)).scalar_one()
    return {
        "items": [SignalPublic.model_validate(r).model_dump() for r in rows],
        "pagination": Pagination(total=total, limit=limit, offset=offset).model_dump(),
    }


@router.get("/{signal_id}")
async def get_signal(
    signal_id: int,
    session: AsyncSession = Depends(get_session),
) -> SignalPublic:
    row = await session.get(Signal, signal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="signal not found")
    return SignalPublic.model_validate(row)
