"""Scan engine.

Runs a `ScanRun` end-to-end: iterates targets × checks, persists findings,
updates progress + final status on the run row, and broadcasts progress over
the WebSocket hub.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy import select

from backend.db import session_scope
from backend.logging import get_logger
from backend.models import ScanFinding, ScanRun, Service
from backend.scanner.checks import CHECKS, ALL_CHECKS
from backend.scanner.types import Finding
from backend.ws import get_global_hub


async def derive_default_targets() -> list[str]:
    """Targets derived from active service configs.

    For each service we look at `log_source_config` and collect:
      - `scan_targets` (list) — preferred, supports multi-target services
      - `scan_target` / `url` / `hostname` (single string) — v1 fallback

    In an edge-proxy topology all services share one host, so you typically
    only declare `scan_targets` on the catch-all `edge` service.
    """
    async with session_scope() as session:
        rows = (await session.execute(select(Service).where(Service.is_active.is_(True)))).scalars().all()
    targets: list[str] = []
    for s in rows:
        cfg = s.log_source_config or {}
        candidates: list[str] = []
        multi = cfg.get("scan_targets")
        if isinstance(multi, list):
            candidates.extend(str(t) for t in multi if t)
        single = cfg.get("scan_target") or cfg.get("url") or cfg.get("hostname")
        if single:
            candidates.append(str(single))
        for t in candidates:
            if t not in targets:
                targets.append(t)
    return targets


async def _broadcast(payload: dict) -> None:
    try:
        await get_global_hub().broadcast(payload)
    except Exception:
        pass


async def execute_scan_run(
    run_id: uuid.UUID,
    targets: list[str],
    checks: list[str],
) -> None:
    log = get_logger("scanner.engine")
    log.info("scan_run_started", run_id=str(run_id), targets=targets, checks=checks)

    checks = [c for c in checks if c in CHECKS] or ALL_CHECKS
    await _update_run(run_id, status="running", started_at=datetime.now(timezone.utc))
    await _broadcast({
        "type": "scan.run_started",
        "run_id": str(run_id),
        "targets": targets,
        "checks": checks,
    })

    findings_total = 0
    targets_done = 0
    targets_total = len(targets) if targets else 1
    cancelled = False

    for target in targets:
        # Reload status so we can be cancelled mid-run.
        async with session_scope() as session:
            run = await session.get(ScanRun, run_id)
            if run is None:
                return
            if run.status == "cancelled":
                cancelled = True
                break

        for check_name in checks:
            try:
                fn = CHECKS[check_name]
                findings: Iterable[Finding] = await fn(target)
            except Exception as e:
                log.error("scan_check_failed", run_id=str(run_id), target=target, check=check_name, error=str(e))
                await _broadcast({
                    "type": "scan.check_failed",
                    "run_id": str(run_id),
                    "target": target,
                    "check": check_name,
                    "error": str(e),
                })
                continue

            # Persist findings.
            new_rows: list[ScanFinding] = []
            now = datetime.now(timezone.utc)
            async with session_scope() as session:
                for f in findings:
                    row = ScanFinding(
                        run_id=run_id,
                        ts=now,
                        target=f.target,
                        check=f.check,
                        severity=f.severity,
                        title=f.title,
                        detail=f.detail,
                        evidence=f.evidence,
                    )
                    session.add(row)
                    new_rows.append(row)
                await session.flush()
                persisted = [
                    {
                        "id": str(r.id),
                        "target": r.target,
                        "check": r.check,
                        "severity": r.severity,
                        "title": r.title,
                        "detail": r.detail,
                    }
                    for r in new_rows
                ]
            findings_total += len(persisted)
            if persisted:
                await _broadcast({
                    "type": "scan.findings",
                    "run_id": str(run_id),
                    "target": target,
                    "check": check_name,
                    "findings": persisted,
                })

        targets_done += 1
        await _update_run(
            run_id,
            targets_done=targets_done,
            targets_total=targets_total,
            findings_count=findings_total,
        )

    final_status = "cancelled" if cancelled else "completed"
    await _update_run(
        run_id,
        status=final_status,
        finished_at=datetime.now(timezone.utc),
        findings_count=findings_total,
        targets_done=targets_done,
        targets_total=targets_total,
    )
    await _broadcast({
        "type": "scan.run_finished",
        "run_id": str(run_id),
        "status": final_status,
        "findings_count": findings_total,
        "targets_done": targets_done,
        "targets_total": targets_total,
    })
    log.info("scan_run_finished", run_id=str(run_id), status=final_status, findings=findings_total)


async def _update_run(run_id: uuid.UUID, **fields) -> None:
    async with session_scope() as session:
        run = await session.get(ScanRun, run_id)
        if run is None:
            return
        for k, v in fields.items():
            setattr(run, k, v)
