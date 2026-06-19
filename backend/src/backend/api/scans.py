"""Scans router — list runs, list findings, trigger a scan, cancel a run."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import current_user, require_admin
from backend.db import get_session
from backend.logging import get_logger
from backend.models import AuditLog, ScanFinding, ScanRun, User
from backend.schemas import (
    Pagination,
    ScanFindingPublic,
    ScanRunPublic,
    ScanTriggerRequest,
)
from backend.scanner import trigger_scan
from backend.scanner.engine import derive_default_targets

router = APIRouter(prefix="/scans", tags=["scans"])


@router.get("/targets", dependencies=[Depends(current_user)])
async def get_default_targets() -> dict[str, list[str]]:
    """Return the targets that would be scanned if no explicit targets given.

    Used by the manual-trigger dialog to pre-fill / show the user what an
    empty-target run will actually hit.
    """
    return {"targets": await derive_default_targets()}


@router.get("/runs", dependencies=[Depends(current_user)])
async def list_runs(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    status_filter: list[str] | None = Query(default=None, alias="status"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    q = select(ScanRun)
    count_q = select(func.count()).select_from(ScanRun)
    if status_filter:
        q = q.where(ScanRun.status.in_(status_filter))
        count_q = count_q.where(ScanRun.status.in_(status_filter))
    q = q.order_by(ScanRun.ts.desc()).limit(limit).offset(offset)
    rows = (await session.execute(q)).scalars().all()
    total = (await session.execute(count_q)).scalar_one()
    return {
        "items": [ScanRunPublic.model_validate(r).model_dump() for r in rows],
        "pagination": Pagination(total=total, limit=limit, offset=offset).model_dump(),
    }


@router.get("/runs/{run_id}", response_model=ScanRunPublic, dependencies=[Depends(current_user)])
async def get_run(
    run_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> ScanRunPublic:
    run = await session.get(ScanRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="scan run not found")
    return ScanRunPublic.model_validate(run)


@router.get("/runs/{run_id}/findings", response_model=list[ScanFindingPublic], dependencies=[Depends(current_user)])
async def list_run_findings(
    run_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> list[ScanFindingPublic]:
    rows = (
        await session.execute(
            select(ScanFinding)
            .where(ScanFinding.run_id == run_id)
            .order_by(
                # Severity desc then ts desc.
                ScanFinding.severity,
                ScanFinding.ts.desc(),
            )
        )
    ).scalars().all()
    # Order by severity rank after the fact (SQL doesn't know the rank).
    rank = {"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1}
    rows_sorted = sorted(rows, key=lambda r: (-rank.get(r.severity, 0), r.ts))
    return [ScanFindingPublic.model_validate(r) for r in rows_sorted]


@router.get("/findings", dependencies=[Depends(current_user)])
async def list_findings(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    severity: list[str] | None = Query(default=None),
    check: list[str] | None = Query(default=None),
    target: str | None = None,
    session: AsyncSession = Depends(get_session),
) -> dict:
    q = select(ScanFinding)
    count_q = select(func.count()).select_from(ScanFinding)
    if severity:
        q = q.where(ScanFinding.severity.in_(severity))
        count_q = count_q.where(ScanFinding.severity.in_(severity))
    if check:
        q = q.where(ScanFinding.check.in_(check))
        count_q = count_q.where(ScanFinding.check.in_(check))
    if target:
        q = q.where(ScanFinding.target == target)
        count_q = count_q.where(ScanFinding.target == target)
    q = q.order_by(ScanFinding.ts.desc()).limit(limit).offset(offset)
    rows = (await session.execute(q)).scalars().all()
    total = (await session.execute(count_q)).scalar_one()
    return {
        "items": [ScanFindingPublic.model_validate(r).model_dump() for r in rows],
        "pagination": Pagination(total=total, limit=limit, offset=offset).model_dump(),
    }


@router.post("/runs", response_model=ScanRunPublic, status_code=201)
async def trigger(
    body: ScanTriggerRequest,
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> ScanRunPublic:
    log = get_logger("api.scans")
    run_id = await trigger_scan(
        triggered_by="manual",
        targets=body.targets,
        checks=body.checks,
        user_id=user.id,
    )
    # Audit + return the freshly-created row.
    session.add(
        AuditLog(
            actor_user_id=user.id,
            actor_kind="user",
            action="scan.trigger",
            target_type="scan_run",
            target_id=str(run_id),
            after={
                "targets": body.targets,
                "checks": body.checks,
            },
            request_ip=request.client.host if request.client else None,
        )
    )
    await session.commit()

    run = await session.get(ScanRun, run_id)
    if run is None:
        # Race: row was just inserted in another session and might not be
        # visible here yet; return a minimal stub.
        raise HTTPException(status_code=202, detail="scan queued")
    log.info("scan_triggered", run_id=str(run_id), user=str(user.id))
    return ScanRunPublic.model_validate(run)


@router.post("/runs/{run_id}/cancel", response_model=ScanRunPublic)
async def cancel(
    run_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> ScanRunPublic:
    run = await session.get(ScanRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="scan run not found")
    if run.status not in ("pending", "running"):
        raise HTTPException(status_code=400, detail=f"cannot cancel run in status '{run.status}'")
    run.status = "cancelled"
    session.add(
        AuditLog(
            actor_user_id=user.id,
            actor_kind="user",
            action="scan.cancel",
            target_type="scan_run",
            target_id=str(run.id),
            before={"status": "running"},
            after={"status": "cancelled"},
            request_ip=request.client.host if request.client else None,
        )
    )
    await session.commit()
    return ScanRunPublic.model_validate(run)
