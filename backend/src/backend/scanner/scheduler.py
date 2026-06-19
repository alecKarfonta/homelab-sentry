"""Scan scheduler.

Two sources of scan runs:
1. Periodic — runs on `SCAN_INTERVAL_SECONDS` interval against derived targets.
2. Manual — listens on the `scan.trigger` Redis pub/sub channel for a payload
   with optional `targets` and `checks` keys; creates a run and executes it.

Both paths go through `execute_scan_run` in a fresh asyncio task so manual
triggers don't block the periodic loop or each other.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from backend.config import get_settings
from backend.db import session_scope
from backend.logging import get_logger
from backend.models import ScanRun
from backend.redis_client import get_redis
from backend.scanner.checks import ALL_CHECKS
from backend.scanner.engine import derive_default_targets, execute_scan_run

SCAN_INTERVAL_SECONDS_DEFAULT = 6 * 3600  # 6h


async def _create_run(
    triggered_by: str,
    targets: list[str] | None = None,
    checks: list[str] | None = None,
    user_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, list[str], list[str]]:
    if targets is None:
        targets = await derive_default_targets()
    if checks is None or not checks:
        checks = list(ALL_CHECKS)
    run = ScanRun(
        ts=datetime.now(timezone.utc),
        triggered_by=triggered_by,
        triggered_by_user_id=user_id,
        status="pending",
        targets=targets,
        checks=checks,
        targets_total=len(targets),
    )
    async with session_scope() as session:
        session.add(run)
        await session.flush()
        run_id = run.id
    return run_id, targets, checks


async def trigger_scan(
    triggered_by: str = "manual",
    targets: list[str] | None = None,
    checks: list[str] | None = None,
    user_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Public entrypoint used by the API. Creates the run row and kicks
    execution via the Redis pub/sub channel — the scheduler picks it up so the
    API request returns immediately. Falls back to direct execution if no
    worker is running (homelab-friendly).
    """
    run_id, resolved_targets, resolved_checks = await _create_run(
        triggered_by=triggered_by, targets=targets, checks=checks, user_id=user_id
    )
    payload = json.dumps(
        {
            "run_id": str(run_id),
            "targets": resolved_targets,
            "checks": resolved_checks,
            "fallback_direct": True,
        }
    )
    try:
        await get_redis().publish("scan.trigger", payload)
    except Exception as e:  # pragma: no cover
        get_logger("scanner.scheduler").warning("scan_publish_failed", error=str(e))
        # Execute directly as fallback (keeps manual UI usable without a worker).
        asyncio.create_task(execute_scan_run(run_id, resolved_targets, resolved_checks))
    return run_id


async def run_scan_scheduler(stop_event: asyncio.Event) -> None:
    log = get_logger("scanner.scheduler")
    settings = get_settings()
    interval = settings.scan_interval_seconds or SCAN_INTERVAL_SECONDS_DEFAULT
    log.info("scan_scheduler_started", interval_s=interval)

    # Periodic loop.
    async def periodic() -> None:
        while not stop_event.is_set():
            try:
                run_id, targets, checks = await _create_run(triggered_by="schedule")
                await execute_scan_run(run_id, targets, checks)
            except Exception as e:  # pragma: no cover
                log.error("scan_periodic_failed", error=str(e))
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    # Manual trigger listener.
    async def listener() -> None:
        redis = get_redis()
        try:
            pubsub = redis.pubsub()
            await pubsub.subscribe("scan.trigger")
            while not stop_event.is_set():
                try:
                    msg = await asyncio.wait_for(pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0), timeout=2.0)
                except asyncio.TimeoutError:
                    continue
                if msg is None or msg.get("type") != "message":
                    continue
                await _handle_trigger(msg.get("data"))
        except Exception as e:  # pragma: no cover
            log.error("scan_listener_failed", error=str(e))

    async def _handle_trigger(raw: Any) -> None:
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
            run_id_str = data.get("run_id")
            if not run_id_str:
                return
            run_id = uuid.UUID(run_id_str)
            targets = data.get("targets") or []
            checks = data.get("checks") or []
            asyncio.create_task(execute_scan_run(run_id, targets, checks))
            log.info("scan_manual_triggered", run_id=run_id_str, targets=targets)
        except Exception as e:  # pragma: no cover
            log.error("scan_trigger_handle_failed", error=str(e))

    ptask = asyncio.create_task(periodic(), name="scan.periodic")
    ltask = asyncio.create_task(listener(), name="scan.listener")
    try:
        await stop_event.wait()
    finally:
        ptask.cancel()
        ltask.cancel()
        await asyncio.gather(ptask, ltask, return_exceptions=True)
        log.info("scan_scheduler_stopped")


__all__ = ["run_scan_scheduler", "trigger_scan", "SCAN_INTERVAL_SECONDS_DEFAULT"]
