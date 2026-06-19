"""Alerts router — list + ack."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import current_user, require_admin
from backend.db import get_session
from backend.models import Alert, AuditLog, User
from backend.schemas import AlertPublic, Pagination

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", dependencies=[Depends(current_user)])
async def list_alerts(
    status_filter: list[str] | None = Query(default=None, alias="status"),
    severity: list[str] | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> dict:
    q = select(Alert)
    count_q = select(func.count()).select_from(Alert)
    if status_filter:
        q = q.where(Alert.status.in_(status_filter))
        count_q = count_q.where(Alert.status.in_(status_filter))
    if severity:
        q = q.where(Alert.severity.in_(severity))
        count_q = count_q.where(Alert.severity.in_(severity))

    q = q.order_by(Alert.ts.desc()).limit(limit).offset(offset)
    rows = (await session.execute(q)).scalars().all()
    total = (await session.execute(count_q)).scalar_one()
    return {
        "items": [AlertPublic.model_validate(r).model_dump() for r in rows],
        "pagination": Pagination(total=total, limit=limit, offset=offset).model_dump(),
    }


@router.post("/{alert_id}/ack", response_model=AlertPublic)
async def ack_alert(
    alert_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> AlertPublic:
    alert = await session.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="alert not found")
    before = {"status": alert.status}
    alert.status = "acknowledged"
    alert.acknowledged_by = user.id
    alert.acknowledged_at = datetime.now(timezone.utc)
    session.add(
        AuditLog(
            actor_user_id=user.id,
            actor_kind="user",
            action="alert.ack",
            target_type="alert",
            target_id=str(alert.id),
            before=before,
            after={"status": "acknowledged"},
            request_ip=request.client.host if request.client else None,
        )
    )
    await session.commit()
    return AlertPublic.model_validate(alert)


@router.post("/ack-all", dependencies=[Depends(require_admin)])
async def ack_all_alerts(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    now = datetime.now(timezone.utc)
    q = select(Alert).where(Alert.status == "firing")
    rows = (await session.execute(q)).scalars().all()
    for alert in rows:
        alert.status = "acknowledged"
        alert.acknowledged_by = user.id
        alert.acknowledged_at = now
    await session.commit()
    return {"acked": len(rows)}
