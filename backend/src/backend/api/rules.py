"""Rules router — list, enable/disable, edit params + overrides."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import current_user, require_admin
from backend.db import get_session
from backend.models import AuditLog, Rule, Signal, User
from backend.schemas import RulePublic, RuleUpdate, validate_params_against_schema

router = APIRouter(prefix="/rules", tags=["rules"])


async def _with_hits(rules: list[Rule], session: AsyncSession) -> list[RulePublic]:
    """Attach per-rule hit counts (last 24h) to RulePublic rows."""
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    if rules:
        q = (
            select(Signal.rule_id, func.count(Signal.id))
            .where(Signal.ts >= since, Signal.rule_id.in_([r.id for r in rules]))
            .group_by(Signal.rule_id)
        )
        rows = (await session.execute(q)).all()
        hit_map: dict[uuid.UUID, int] = {rid: cnt for rid, cnt in rows}
    else:
        hit_map = {}
    out: list[RulePublic] = []
    for r in rules:
        rp = RulePublic.model_validate(r)
        rp.hits_24h = hit_map.get(r.id, 0)
        out.append(rp)
    return out


@router.get("", response_model=list[RulePublic], dependencies=[Depends(current_user)])
async def list_rules(session: AsyncSession = Depends(get_session)) -> list[RulePublic]:
    result = await session.execute(select(Rule).order_by(Rule.category, Rule.slug))
    return await _with_hits(list(result.scalars().all()), session)


@router.get("/{rule_id}", response_model=RulePublic, dependencies=[Depends(current_user)])
async def get_rule(
    rule_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> RulePublic:
    rule = await session.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="rule not found")
    out = await _with_hits([rule], session)
    return out[0]


@router.patch("/{rule_id}", response_model=RulePublic)
async def update_rule(
    rule_id: uuid.UUID,
    body: RuleUpdate,
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> RulePublic:
    rule = await session.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="rule not found")

    before = {
        "is_enabled": rule.is_enabled,
        "params": dict(rule.params or {}),
        "overrides": dict(rule.overrides or {}),
    }

    if body.is_enabled is not None:
        rule.is_enabled = body.is_enabled

    if body.params is not None:
        # Merge on top of existing params (don't drop unspecified keys).
        try:
            validate_params_against_schema(body.params, rule.params_schema or {})
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        merged = dict(rule.params or {})
        merged.update(body.params)
        rule.params = merged

    # Overrides for the tunable metadata (severity/auto_block/alert/ttl_hours).
    if any(
        v is not None
        for v in (body.severity, body.auto_block, body.alert, body.ttl_hours)
    ):
        overrides = dict(rule.overrides or {})
        if body.severity is not None:
            overrides["severity"] = body.severity
        if body.auto_block is not None:
            overrides["auto_block"] = body.auto_block
        if body.alert is not None:
            overrides["alert"] = body.alert
        if body.ttl_hours is not None:
            overrides["ttl_hours"] = body.ttl_hours
        rule.overrides = overrides

    rule.updated_at = datetime.now(timezone.utc)

    session.add(
        AuditLog(
            actor_user_id=user.id,
            actor_kind="user",
            action="rule.update",
            target_type="rule",
            target_id=str(rule.id),
            before=before,
            after={
                "is_enabled": rule.is_enabled,
                "params": rule.params,
                "overrides": rule.overrides,
            },
            request_ip=request.client.host if request.client else None,
        )
    )
    await session.commit()
    out = await _with_hits([rule], session)
    return out[0]


@router.post("/{rule_id}/reset", response_model=RulePublic)
async def reset_rule_overrides(
    rule_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> RulePublic:
    """Clear overrides + restore params from the rule's params_schema defaults."""
    rule = await session.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="rule not found")
    before = {"overrides": dict(rule.overrides or {}), "params": dict(rule.params or {})}
    rule.overrides = {}
    defaults = ((rule.params_schema or {}).get("default") or {})
    rule.params = dict(defaults)
    rule.updated_at = datetime.now(timezone.utc)
    session.add(
        AuditLog(
            actor_user_id=user.id,
            actor_kind="user",
            action="rule.reset",
            target_type="rule",
            target_id=str(rule.id),
            before=before,
            after={"overrides": {}, "params": rule.params},
            request_ip=request.client.host if request.client else None,
        )
    )
    await session.commit()
    out = await _with_hits([rule], session)
    return out[0]
