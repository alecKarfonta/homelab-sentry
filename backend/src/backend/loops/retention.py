"""Retention loop.

Drops `http_events` rows older than `EVENT_RETENTION_DAYS` days. Runs every 6
hours by default. A separate task resolves stale firing alerts.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update

from backend.config import get_settings
from backend.db import session_scope
from backend.logging import get_logger
from backend.models import Alert, HttpEvent, IpBlock

RETENTION_RUN_INTERVAL_SECONDS = 6 * 3600
ALERT_RESOLVE_AFTER_MINUTES = 15


async def run_retention_loop(stop_event: asyncio.Event) -> None:
    log = get_logger("retention")
    settings = get_settings()
    log.info(
        "retention_started",
        event_retention_days=settings.event_retention_days,
        interval_s=RETENTION_RUN_INTERVAL_SECONDS,
    )

    while not stop_event.is_set():
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(days=settings.event_retention_days)
            async with session_scope() as session:
                result = await session.execute(
                    delete(HttpEvent).where(HttpEvent.ts < cutoff)
                )
                deleted = result.rowcount or 0
                if deleted:
                    log.info("retention_events_deleted", count=deleted, cutoff=cutoff.isoformat())

            # Expire blocks whose TTL has elapsed.
            now = datetime.now(timezone.utc)
            async with session_scope() as session:
                expired = (
                    await session.execute(
                        update(IpBlock)
                        .where(
                            IpBlock.status.in_(["active", "pending_apply"]),
                            IpBlock.expires_at.is_not(None),
                            IpBlock.expires_at < now,
                        )
                        .values(status="pending_remove")
                    )
                )
                if expired.rowcount:
                    log.info("retention_blocks_expired", count=expired.rowcount)

            # Resolve firing alerts that have been quiet for a while.
            quiet_after = now - timedelta(minutes=ALERT_RESOLVE_AFTER_MINUTES)
            async with session_scope() as session:
                resolved = (
                    await session.execute(
                        update(Alert)
                        .where(
                            Alert.status == "firing",
                            Alert.last_signal_ts.is_not(None),
                            Alert.last_signal_ts < quiet_after,
                        )
                        .values(status="resolved")
                    )
                )
                if resolved.rowcount:
                    log.info("retention_alerts_resolved", count=resolved.rowcount)
        except Exception as e:  # pragma: no cover
            log.error("retention_failed", error=str(e))

        try:
            await asyncio.wait_for(
                stop_event.wait(), timeout=RETENTION_RUN_INTERVAL_SECONDS
            )
        except asyncio.TimeoutError:
            pass
