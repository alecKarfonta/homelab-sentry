"""Blocks router — list/create/update IP blocks.

The write paths enforce lockout prevention (allowlist check) and emit audit log
entries + enforcement action messages.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.actions.dispatcher import enqueue_enforcement_for_block
from backend.auth import current_user, require_admin
from backend.config import get_settings
from backend.db import get_session
from backend.logging import get_logger
from backend.models import AuditLog, IpBlock, Service, User
from backend.schemas import BlockCreate, BlockPublic, Pagination

router = APIRouter(prefix="/blocks", tags=["blocks"])


async def _get_all_services(session: AsyncSession) -> list[Service]:
    result = await session.execute(select(Service).where(Service.is_active.is_(True)))
    return list(result.scalars().all())


async def _audit(
    session: AsyncSession,
    *,
    user: User | None,
    action: str,
    target_type: str,
    target_id: str,
    before: dict | None = None,
    after: dict | None = None,
    request_ip: str | None = None,
) -> None:
    entry = AuditLog(
        actor_user_id=user.id if user else None,
        actor_kind="user" if user else "system",
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=before or {},
        after=after or {},
        request_ip=request_ip,
    )
    session.add(entry)


@router.get("", dependencies=[Depends(current_user)])
async def list_blocks(
    status_filter: list[str] | None = Query(default=None, alias="status"),
    service_id: uuid.UUID | None = None,
    client_ip: str | None = None,
    source: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> dict:
    q = select(IpBlock)
    count_q = select(func.count()).select_from(IpBlock)
    if status_filter:
        q = q.where(IpBlock.status.in_(status_filter))
        count_q = count_q.where(IpBlock.status.in_(status_filter))
    if service_id is not None:
        q = q.where(IpBlock.service_id == service_id)
        count_q = count_q.where(IpBlock.service_id == service_id)
    if client_ip is not None:
        q = q.where(IpBlock.client_ip == client_ip)
        count_q = count_q.where(IpBlock.client_ip == client_ip)
    if source is not None:
        q = q.where(IpBlock.source == source)
        count_q = count_q.where(IpBlock.source == source)

    q = q.order_by(IpBlock.created_at.desc()).limit(limit).offset(offset)
    rows = (await session.execute(q)).scalars().all()
    total = (await session.execute(count_q)).scalar_one()
    return {
        "items": [BlockPublic.model_validate(r).model_dump() for r in rows],
        "pagination": Pagination(total=total, limit=limit, offset=offset).model_dump(),
    }


@router.post("", response_model=list[BlockPublic], status_code=201)
async def create_block(
    body: BlockCreate,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> list[BlockPublic]:
    settings = get_settings()
    log = get_logger("api.blocks")

    # Lockout prevention — allowlist can never be blocked.
    if settings.is_allowlisted(body.ip):
        log.warning("block_denied_allowlist", ip=body.ip, user=str(user.id))
        raise HTTPException(
            status_code=400,
            detail=f"{body.ip} is allowlisted and cannot be blocked",
        )

    services = await _get_all_services(session)
    if body.everywhere:
        target_services = services
    else:
        wanted = set(body.service_ids)
        target_services = [s for s in services if s.id in wanted]
    if not target_services:
        raise HTTPException(status_code=400, detail="no matching services selected")

    ttl_hours = body.ttl_hours or settings.block_default_ttl_hours
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)

    created: list[IpBlock] = []
    for svc in target_services:
        # Upsert semantics: existing active/pending block on (ip, service) extends TTL.
        existing_q = select(IpBlock).where(
            IpBlock.client_ip == body.ip,
            IpBlock.service_id == svc.id,
            IpBlock.status.in_(["pending_apply", "active"]),
        )
        existing = (await session.execute(existing_q)).scalar_one_or_none()
        if existing is not None:
            existing.expires_at = expires_at
            existing.reason = body.reason
            existing.status = "pending_apply"
            existing.last_error = None
            existing.severity = "high"
            created.append(existing)
        else:
            block = IpBlock(
                client_ip=body.ip,
                service_id=svc.id,
                reason=body.reason,
                source="manual",
                severity="high",
                status="pending_apply",
                created_by_user_id=user.id,
                expires_at=expires_at,
            )
            session.add(block)
            created.append(block)

    await session.flush()
    for b in created:
        await _audit(
            session,
            user=user,
            action="block.create",
            target_type="ip_block",
            target_id=str(b.id),
            after={"ip": body.ip, "service_id": str(b.service_id), "reason": body.reason},
            request_ip=request.client.host if request.client else None,
        )
    await session.commit()

    # Kick enforcement per block.
    for b in created:
        await enqueue_enforcement_for_block(b)

    log.info("block_created", ip=body.ip, services=[s.name for s in target_services], user=str(user.id))
    return [BlockPublic.model_validate(b) for b in created]


@router.delete("/{block_id}")
async def unblock(
    block_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    block = await session.get(IpBlock, block_id)
    if block is None:
        raise HTTPException(status_code=404, detail="block not found")
    before_status = block.status
    block.status = "pending_remove"
    block.removed_at = datetime.now(timezone.utc)
    await _audit(
        session,
        user=user,
        action="block.remove",
        target_type="ip_block",
        target_id=str(block.id),
        before={"status": before_status},
        after={"status": "pending_remove"},
        request_ip=request.client.host if request.client else None,
    )
    await session.commit()
    # Enforcement will pick this up via pending_remove and re-render.
    return {"status": "pending_remove", "block_id": str(block_id)}
