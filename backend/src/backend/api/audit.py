"""Audit log router — read-only."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import current_user
from backend.db import get_session
from backend.models import AuditLog
from backend.schemas import AuditLogPublic, Pagination

router = APIRouter(prefix="/audit", tags=["audit"], dependencies=[Depends(current_user)])


@router.get("")
async def list_audit(
    action: str | None = None,
    actor_kind: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    target_type: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> dict:
    q = select(AuditLog)
    count_q = select(func.count()).select_from(AuditLog)
    if action is not None:
        q = q.where(AuditLog.action == action)
        count_q = count_q.where(AuditLog.action == action)
    if actor_kind is not None:
        q = q.where(AuditLog.actor_kind == actor_kind)
        count_q = count_q.where(AuditLog.actor_kind == actor_kind)
    if actor_user_id is not None:
        q = q.where(AuditLog.actor_user_id == actor_user_id)
        count_q = count_q.where(AuditLog.actor_user_id == actor_user_id)
    if target_type is not None:
        q = q.where(AuditLog.target_type == target_type)
        count_q = count_q.where(AuditLog.target_type == target_type)

    q = q.order_by(AuditLog.ts.desc()).limit(limit).offset(offset)
    rows = (await session.execute(q)).scalars().all()
    total = (await session.execute(count_q)).scalar_one()
    return {
        "items": [AuditLogPublic.model_validate(r).model_dump() for r in rows],
        "pagination": Pagination(total=total, limit=limit, offset=offset).model_dump(),
    }
