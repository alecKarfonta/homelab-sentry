"""Aggregate router — overview stats, top attackers, attack categories.

All queries bounded by the global time window the frontend selects (default 24h).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
import sqlalchemy as sa
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import current_user
from backend.db import get_session
from backend.models import Alert, HttpEvent, IpBlock, Rule, Service, Signal
from backend.schemas import (
    AttackCategorySlice,
    AttackerRow,
    AlertsOverTimeBucket,
    AttackerLeaderRow,
    AttackCategoryOverTimeCell,
    GeoRow,
    HourDayHeatCell,
    OverviewStats,
    ServiceHealth,
    ServiceTrafficPoint,
    SeverityTimeBucket,
    StatusBreakdown,
    TimeBucket,
)

router = APIRouter(prefix="/aggregate", tags=["aggregate"], dependencies=[Depends(current_user)])


SEVERITY_RANK = {"info": 1, "low": 2, "medium": 3, "high": 4, "critical": 5}


@router.get("/overview", response_model=OverviewStats)
async def overview(
    minutes: int = Query(default=1440, ge=1, le=43200),  # default 24h
    session: AsyncSession = Depends(get_session),
) -> OverviewStats:
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)

    events_24h = (
        await session.execute(
            select(func.count()).select_from(HttpEvent).where(HttpEvent.ts >= since)
        )
    ).scalar_one()
    signals_24h = (
        await session.execute(
            select(func.count()).select_from(Signal).where(Signal.ts >= since)
        )
    ).scalar_one()
    active_blocks = (
        await session.execute(
            select(func.count())
            .select_from(IpBlock)
            .where(IpBlock.status.in_(["pending_apply", "active"]))
        )
    ).scalar_one()
    firing_alerts = (
        await session.execute(
            select(func.count()).select_from(Alert).where(Alert.status == "firing")
        )
    ).scalar_one()
    pending_blocks = (
        await session.execute(
            select(func.count())
            .select_from(IpBlock)
            .where(IpBlock.status == "pending_apply")
        )
    ).scalar_one()

    # Composite health: start at 100, deduct for pending blocks and firing alerts.
    health = max(
        0,
        100 - min(60, pending_blocks * 5) - min(20, firing_alerts * 2),
    )

    return OverviewStats(
        events_24h=events_24h,
        signals_24h=signals_24h,
        active_blocks=active_blocks,
        firing_alerts=firing_alerts,
        pending_blocks=pending_blocks,
        health_score=health,
        enforcement_lag_p95_seconds=None,
    )


@router.get("/events-rate", response_model=list[TimeBucket])
async def events_rate(
    minutes: int = Query(default=1440, ge=1, le=43200),
    session: AsyncSession = Depends(get_session),
) -> list[TimeBucket]:
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    bucket = func.date_trunc("minute", HttpEvent.ts).label("bucket")
    q = (
        select(bucket, func.count())
        .where(HttpEvent.ts >= since)
        .group_by(bucket)
        .order_by(bucket)
    )
    rows = (await session.execute(q)).all()
    return [TimeBucket(ts=b, count=c) for b, c in rows]


@router.get("/top-attackers", response_model=list[AttackerRow])
async def top_attackers(
    minutes: int = Query(default=1440, ge=1, le=43200),
    limit: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
) -> list[AttackerRow]:
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    # Group signals by client_ip; count + max severity.
    subq = (
        select(
            Signal.client_ip.label("ip"),
            func.count(Signal.id).label("signals"),
            func.max(Signal.ts).label("last_seen"),
        )
        .where(Signal.client_ip.is_not(None))
        .where(Signal.ts >= since)
        .group_by(Signal.client_ip)
        .order_by(func.count(Signal.id).desc())
        .limit(limit)
    ).subquery()

    # Join event count.
    event_counts = (
        select(HttpEvent.client_ip.label("ip"), func.count(HttpEvent.id).label("hits"))
        .where(HttpEvent.ts >= since)
        .group_by(HttpEvent.client_ip)
    ).subquery()

    blocked_ips = (
        select(IpBlock.client_ip.label("ip"))
        .where(IpBlock.status.in_(["pending_apply", "active"]))
        .distinct()
    ).subquery()

    q = (
        select(
            subq.c.ip,
            subq.c.signals,
            subq.c.last_seen,
            func.coalesce(event_counts.c.hits, 0).label("hits"),
            blocked_ips.c.ip.is_not(None).label("blocked"),
        )
        .outerjoin(event_counts, event_counts.c.ip == subq.c.ip)
        .outerjoin(blocked_ips, blocked_ips.c.ip == subq.c.ip)
        .order_by(subq.c.signals.desc())
    )
    rows = (await session.execute(q)).all()
    return [
        AttackerRow(
            client_ip=str(r.ip),
            hits=r.hits,
            signals=r.signals,
            severity_max=None,  # filled by per-IP query if needed
            last_seen=r.last_seen,
            blocked=r.blocked,
        )
        for r in rows
    ]


@router.get("/attack-categories", response_model=list[AttackCategorySlice])
async def attack_categories(
    minutes: int = Query(default=1440, ge=1, le=43200),
    session: AsyncSession = Depends(get_session),
) -> list[AttackCategorySlice]:
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    q = (
        select(Rule.category, func.count(Signal.id))
        .join(Rule, Rule.id == Signal.rule_id)
        .where(Signal.ts >= since)
        .group_by(Rule.category)
        .order_by(func.count(Signal.id).desc())
    )
    rows = (await session.execute(q)).all()
    return [AttackCategorySlice(category=cat, count=cnt) for cat, cnt in rows]


@router.get("/services-health", response_model=list[ServiceHealth])
async def services_health(
    minutes: int = Query(default=60, ge=1, le=1440),
    session: AsyncSession = Depends(get_session),
) -> list[ServiceHealth]:
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    services = (
        await session.execute(select(Service).order_by(Service.name))
    ).scalars().all()

    out: list[ServiceHealth] = []
    for svc in services:
        events_1h = (
            await session.execute(
                select(func.count())
                .select_from(HttpEvent)
                .where(HttpEvent.service_id == svc.id, HttpEvent.ts >= since)
            )
        ).scalar_one()
        blocks = (
            await session.execute(
                select(func.count())
                .select_from(IpBlock)
                .where(
                    IpBlock.service_id == svc.id,
                    IpBlock.status.in_(["pending_apply", "active"]),
                )
            )
        ).scalar_one()
        last_failed = (
            await session.execute(
                select(IpBlock.last_error)
                .where(IpBlock.service_id == svc.id, IpBlock.status == "failed")
                .order_by(IpBlock.last_retry_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        out.append(
            ServiceHealth(
                service_id=svc.id,
                name=svc.name,
                color=svc.color,
                is_active=svc.is_active,
                events_1h=events_1h,
                blocks=blocks,
                last_reload_ok=last_failed is None,
                last_error=last_failed,
            )
        )
    return out


# ---------------------------------------------------------------------------
# Analytics — rich visualization endpoints
# ---------------------------------------------------------------------------


@router.get("/events-by-severity", response_model=list[SeverityTimeBucket])
async def events_by_severity(
    minutes: int = Query(default=1440, ge=1, le=43200),
    bucket_minutes: int = Query(default=15, ge=1, le=1440),
    service_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_session),
) -> list[SeverityTimeBucket]:
    """Events per time bucket, broken out by signal severity on the same event.

    Each event's severity is its highest-severity signal (via http_event_id);
    events with no signal go to "info". This produces a stacked-by-severity
    area chart where a scanner wave shows as a red/orange spike on top of the
    blue baseline.
    """
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    span_s = max(bucket_minutes * 60, 60)

    # Highest-severity signal per event (or 'info' if no signal).
    # SEVERITY_RANK maps the severity string to an int for max().
    rank_case = func.coalesce(
        func.max(
            func.cast(
                case(
                    *[
                        (Signal.severity == s, rank)
                        for s, rank in SEVERITY_RANK.items()
                    ],
                    else_=0,
                ),
                type_=sa.Integer,
            )
        ),
        0,
    ).label("max_rank")

    epoch = func.extract("epoch", HttpEvent.ts)
    bucket_id = (epoch - (epoch % span_s)).label("bucket_id")

    q = (
        select(bucket_id, rank_case)
        .select_from(HttpEvent)
        .outerjoin(
            Signal,
            (Signal.http_event_id == HttpEvent.id) & (Signal.ts >= since),
        )
        .where(HttpEvent.ts >= since)
        .group_by(bucket_id)
    )
    if service_id is not None:
        q = q.where(HttpEvent.service_id == service_id)

    rows = (await session.execute(q)).all()
    buckets: dict[int, SeverityTimeBucket] = {}
    # Reverse rank map for setattr.
    rank_to_sev = {v: k for k, v in SEVERITY_RANK.items()}
    for bid, max_rank in rows:
        if bid is None:
            continue
        anchor = datetime.fromtimestamp(float(bid), tz=timezone.utc)
        bucket = buckets.setdefault(int(bid), SeverityTimeBucket(ts=anchor))
        sev = rank_to_sev.get(int(max_rank or 0), "info")
        setattr(bucket, sev, getattr(bucket, sev) + 1)
    return sorted(buckets.values(), key=lambda b: b.ts)


@router.get("/attacks-heatmap", response_model=list[HourDayHeatCell])
async def attacks_heatmap(
    minutes: int = Query(default=10080, ge=60, le=43200),  # default 7d
    session: AsyncSession = Depends(get_session),
) -> list[HourDayHeatCell]:
    """Signals binned by (day-of-week, hour-of-day). 7×24 grid.

    ISO day-of-week is 1..7 (Mon..Sun); we subtract 1 so Mon=0.
    """
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    dow = ((func.extract("isodow", Signal.ts) - 1)).label("dow")
    hr = func.extract("hour", Signal.ts).label("hr")
    q = (
        select(dow, hr, func.count())
        .where(Signal.ts >= since)
        .group_by(dow, hr)
    )
    rows = (await session.execute(q)).all()
    out: list[HourDayHeatCell] = []
    for d, h, c in rows:
        if d is None or h is None:
            continue
        out.append(HourDayHeatCell(day_of_week=int(d), hour=int(h), count=int(c)))
    return out


@router.get("/alerts-over-time", response_model=list[AlertsOverTimeBucket])
async def alerts_over_time(
    days: int = Query(default=30, ge=1, le=365),
    session: AsyncSession = Depends(get_session),
) -> list[AlertsOverTimeBucket]:
    """Alerts per day, broken out by final status. Daily buckets over `days`."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    day = func.date_trunc("day", Alert.ts).label("day")
    q = (
        select(day, Alert.status, func.count())
        .where(Alert.ts >= since)
        .group_by(day, Alert.status)
        .order_by(day)
    )
    rows = (await session.execute(q)).all()
    by_day: dict[datetime, AlertsOverTimeBucket] = {}
    for d, status, c in rows:
        bucket = by_day.setdefault(d, AlertsOverTimeBucket(ts=d))
        if status in ("firing", "acknowledged", "resolved"):
            setattr(bucket, status, getattr(bucket, status) + int(c))
    return list(by_day.values())


@router.get("/services-traffic", response_model=list[ServiceTrafficPoint])
async def services_traffic(
    minutes: int = Query(default=60, ge=5, le=1440),
    bucket_minutes: int = Query(default=5, ge=1, le=60),
    session: AsyncSession = Depends(get_session),
) -> list[ServiceTrafficPoint]:
    """Per-service event counts in time buckets — for multi-line traffic chart."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    span_s = max(bucket_minutes * 60, 60)
    epoch = func.extract("epoch", HttpEvent.ts).label("epoch")
    bucket_id = (epoch - (epoch % span_s)).label("bucket_id")
    q = (
        select(
            bucket_id,
            HttpEvent.service_id,
            func.count(),
        )
        .where(HttpEvent.ts >= since)
        .group_by(bucket_id, HttpEvent.service_id)
        .order_by(bucket_id)
    )
    rows = (await session.execute(q)).all()
    services = {
        s.id: s
        for s in (
            await session.execute(select(Service).where(Service.is_active.is_(True)))
        ).scalars().all()
    }
    out: list[ServiceTrafficPoint] = []
    for bid, svc_id, cnt in rows:
        if bid is None or svc_id not in services:
            continue
        svc = services[svc_id]
        ts = datetime.fromtimestamp(float(bid), tz=timezone.utc)
        out.append(
            ServiceTrafficPoint(
                service_id=svc.id,
                name=svc.name,
                color=svc.color,
                ts=ts,
                count=int(cnt),
            )
        )
    return out


@router.get("/attack-leaders", response_model=list[AttackerLeaderRow])
async def attack_leaders(
    minutes: int = Query(default=1440, ge=1, le=43200),
    limit: int = Query(default=15, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
) -> list[AttackerLeaderRow]:
    """Top attacker IPs by signal count, with hit counts and block status.

    Differs from /top-attackers by including max-severity per IP.
    """
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    # Per-IP signal aggregates.
    sig_q = (
        select(
            Signal.client_ip.label("ip"),
            func.count(Signal.id).label("signals"),
            func.max(Signal.ts).label("last_seen"),
        )
        .where(Signal.client_ip.is_not(None), Signal.ts >= since)
        .group_by(Signal.client_ip)
        .order_by(func.count(Signal.id).desc())
        .limit(limit)
    ).subquery()

    # Max severity per IP.
    sev_q = (
        select(Signal.client_ip.label("ip"), func.max(Signal.severity).label("sev"))
        .where(Signal.client_ip.is_not(None), Signal.ts >= since)
        .group_by(Signal.client_ip)
    ).subquery()

    event_q = (
        select(HttpEvent.client_ip.label("ip"), func.count(HttpEvent.id).label("hits"))
        .where(HttpEvent.ts >= since)
        .group_by(HttpEvent.client_ip)
    ).subquery()

    blocked_q = (
        select(IpBlock.client_ip.label("ip"))
        .where(IpBlock.status.in_(["pending_apply", "active"]))
        .distinct()
    ).subquery()

    q = (
        select(
            sig_q.c.ip,
            sig_q.c.signals,
            sig_q.c.last_seen,
            func.coalesce(event_q.c.hits, 0).label("hits"),
            sev_q.c.sev.label("sev"),
            blocked_q.c.ip.is_not(None).label("blocked"),
        )
        .outerjoin(event_q, event_q.c.ip == sig_q.c.ip)
        .outerjoin(sev_q, sev_q.c.ip == sig_q.c.ip)
        .outerjoin(blocked_q, blocked_q.c.ip == sig_q.c.ip)
        .order_by(sig_q.c.signals.desc())
    )
    rows = (await session.execute(q)).all()
    return [
        AttackerLeaderRow(
            client_ip=str(r.ip),
            hits=int(r.hits or 0),
            signals=int(r.signals),
            severity_max=r.sev,
            blocked=bool(r.blocked),
            last_seen=r.last_seen,
        )
        for r in rows
    ]


@router.get("/attack-categories-over-time", response_model=list[AttackCategoryOverTimeCell])
async def attack_categories_over_time(
    minutes: int = Query(default=1440, ge=60, le=43200),
    bucket_minutes: int = Query(default=60, ge=5, le=1440),
    session: AsyncSession = Depends(get_session),
) -> list[AttackCategoryOverTimeCell]:
    """Signals per (category, time bucket) — stacked-by-category area chart."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    span_s = max(bucket_minutes * 60, 60)
    epoch = func.extract("epoch", Signal.ts).label("epoch")
    bucket_id = (epoch - (epoch % span_s)).label("bucket_id")
    q = (
        select(bucket_id, Rule.category, func.count())
        .join(Rule, Rule.id == Signal.rule_id)
        .where(Signal.ts >= since)
        .group_by(bucket_id, Rule.category)
        .order_by(bucket_id)
    )
    rows = (await session.execute(q)).all()
    out: list[AttackCategoryOverTimeCell] = []
    for bid, cat, cnt in rows:
        if bid is None:
            continue
        ts = datetime.fromtimestamp(float(bid), tz=timezone.utc)
        out.append(AttackCategoryOverTimeCell(ts=ts, category=cat, count=int(cnt)))
    return out


@router.get("/status-breakdown", response_model=list[StatusBreakdown])
async def status_breakdown(
    minutes: int = Query(default=1440, ge=1, le=43200),
    session: AsyncSession = Depends(get_session),
) -> list[StatusBreakdown]:
    """HTTP status-class distribution (2xx/3xx/4xx/5xx)."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    cls = (func.floor(HttpEvent.status / 100.0) * 100).label("cls")
    q = (
        select(cls, func.count())
        .where(HttpEvent.ts >= since)
        .group_by(cls)
    )
    rows = (await session.execute(q)).all()
    total = sum(int(c) for _, c in rows) or 1
    out: list[StatusBreakdown] = []
    for c, cnt in sorted(rows):
        cn = int(c)
        out.append(
            StatusBreakdown(cls=f"{cn}xx", count=int(cnt), pct=round(int(cnt) * 100 / total, 1))
        )
    return out


@router.get("/top-countries", response_model=list[GeoRow])
async def top_countries(
    minutes: int = Query(default=1440, ge=1, le=43200),
    limit: int = Query(default=12, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
) -> list[GeoRow]:
    """Top countries by signal volume. Will be empty until geo enrichment lands."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    q = (
        select(HttpEvent.client_ip_country, func.count())
        .where(HttpEvent.ts >= since)
        .where(HttpEvent.client_ip_country.is_not(None))
        .group_by(HttpEvent.client_ip_country)
        .order_by(func.count().desc())
        .limit(limit)
    )
    rows = (await session.execute(q)).all()
    return [GeoRow(country=c or "unknown", count=int(cnt)) for c, cnt in rows]
