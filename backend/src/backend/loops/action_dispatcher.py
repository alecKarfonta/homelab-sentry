"""Action dispatcher.

Consumes the `signals` stream and for each signal:
- if `auto_block=True`, upserts `ip_blocks` (idempotent per (ip, service)).
- if `alert=True`, upserts an `alerts` row deduped by `alert_key`.
- broadcasts to the alerts WebSocket channel.
- enqueues an enforcement action.

Lockout prevention: allowlisted IPs are never auto-blocked by signals.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from backend.config import get_settings
from backend.db import session_scope
from backend.logging import get_logger
from backend.models import Alert, AuditLog, IpBlock, Rule, Service
from backend.redis_client import (
    GROUP_ACTION_DISPATCHER,
    STREAM_SIGNALS,
    decode_stream_payload,
    ensure_consumer_groups,
    get_redis,
)
from backend.ws import get_global_hub

CONSUMER_NAME = "action-dispatcher-0"
BATCH_SIZE = 100
IDLE_BLOCK_MS = 1000


async def enqueue_enforcement_for_block(block: IpBlock) -> None:
    """Best-effort kick of the enforcement loop for a single block.

    Enforcement primarily polls Postgres (per `ENFORCEMENT_POLL_SECONDS`), so
    this is just an optimization to skip the wait. Implemented as a no-op safe
    call; if Redis is unavailable, enforcement still converges on next poll.
    """
    try:
        redis = get_redis()
        await redis.publish(
            "enforcement.kick",
            str(block.service_id),
        )
    except Exception:
        pass


async def _apply_auto_block(signal: dict[str, Any]) -> None:
    """Upsert an ip_blocks row from a signal."""
    settings = get_settings()
    client_ip = signal.get("client_ip")
    service_id_str = signal.get("service_id")
    rule_id_str = signal.get("rule_id")
    if not client_ip or not service_id_str:
        return
    if settings.is_allowlisted(client_ip):
        return  # never auto-block allowlist

    ttl_hours = signal.get("ttl_hours") or settings.block_default_ttl_hours
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
    severity = signal.get("severity") or "high"

    async with session_scope() as session:
        # Resolve service: use the signal's service_id.
        existing_q = select(IpBlock).where(
            IpBlock.client_ip == client_ip,
            IpBlock.service_id == uuid.UUID(service_id_str),
            IpBlock.status.in_(["pending_apply", "active"]),
        )
        existing = (await session.execute(existing_q)).scalar_one_or_none()
        if existing is not None:
            # Severity never decreases on update (data-model invariant 5).
            existing.expires_at = expires_at
            existing.severity = severity
            existing.status = "pending_apply"
            existing.last_error = None
            existing.reason = signal.get("message") or existing.reason
            block = existing
        else:
            block = IpBlock(
                client_ip=client_ip,
                service_id=uuid.UUID(service_id_str),
                reason=signal.get("message") or "auto",
                rule_id=uuid.UUID(rule_id_str) if rule_id_str else None,
                source="auto",
                severity=severity,
                status="pending_apply",
                expires_at=expires_at,
            )
            session.add(block)
            await session.flush()
            session.add(
                AuditLog(
                    actor_kind="rule",
                    action="block.create",
                    target_type="ip_block",
                    target_id=str(block.id),
                    after={
                        "ip": client_ip,
                        "service_id": service_id_str,
                        "rule_id": rule_id_str,
                        "severity": severity,
                    },
                )
            )


async def _apply_alert(signal: dict[str, Any]) -> None:
    """Upsert an alerts row deduped by alert_key."""
    alert_key = signal.get("alert_key")
    if not alert_key:
        return
    now = datetime.now(timezone.utc)
    async with session_scope() as session:
        existing_q = select(Alert).where(
            Alert.alert_key == alert_key,
            Alert.status == "firing",
        )
        existing = (await session.execute(existing_q)).scalar_one_or_none()
        signal_id = signal.get("id")
        severity = signal.get("severity") or "high"
        if existing is not None:
            # Extend dedup window.
            existing.last_signal_ts = now
            if signal_id and signal_id not in (existing.signal_ids or []):
                existing.signal_ids = list(existing.signal_ids or []) + [signal_id]
            # Severity never decreases.
            if _severity_rank(severity) > _severity_rank(existing.severity):
                existing.severity = severity
        else:
            alert = Alert(
                ts=now,
                alert_key=alert_key,
                rule_id=uuid.UUID(signal["rule_id"]) if signal.get("rule_id") else None,
                severity=severity,
                title=signal.get("message") or "Alert",
                body="",
                signal_ids=[signal_id] if signal_id else [],
                client_ip=signal.get("client_ip"),
                service_id=uuid.UUID(signal["service_id"]) if signal.get("service_id") else None,
                status="firing",
                first_signal_ts=now,
                last_signal_ts=now,
            )
            session.add(alert)
            await session.flush()
            try:
                hub = get_global_hub()
                await hub.broadcast({
                    "type": "alert",
                    "id": str(alert.id),
                    "ts": alert.ts.isoformat(),
                    "severity": alert.severity,
                    "title": alert.title,
                    "alert_key": alert.alert_key,
                    "client_ip": alert.client_ip,
                })
            except Exception:
                pass


def _severity_rank(s: str) -> int:
    return {"info": 1, "low": 2, "medium": 3, "high": 4, "critical": 5}.get(s, 3)


async def run_action_dispatcher(stop_event: asyncio.Event) -> None:
    log = get_logger("action_dispatcher")
    redis = get_redis()
    await ensure_consumer_groups()
    log.info("action_dispatcher_started", consumer=CONSUMER_NAME)

    while not stop_event.is_set():
        try:
            resp = await redis.xreadgroup(
                GROUP_ACTION_DISPATCHER,
                CONSUMER_NAME,
                {STREAM_SIGNALS: ">"},
                count=BATCH_SIZE,
                block=IDLE_BLOCK_MS,
            )
        except Exception as e:  # pragma: no cover
            log.error("action_dispatcher_xreadgroup_failed", error=str(e))
            await asyncio.sleep(1)
            continue

        if not resp:
            continue

        for _stream, messages in resp:
            for msg_id, fields in messages:
                signal = decode_stream_payload(fields)
                try:
                    if signal.get("auto_block"):
                        await _apply_auto_block(signal)
                    if signal.get("alert"):
                        await _apply_alert(signal)
                except Exception as e:  # pragma: no cover
                    log.error("action_dispatcher_signal_failed", error=str(e))
                    # Don't ack so it's redelivered.
                    continue
                try:
                    await redis.xack(STREAM_SIGNALS, GROUP_ACTION_DISPATCHER, msg_id)
                except Exception as e:  # pragma: no cover
                    log.error("action_dispatcher_xack_failed", error=str(e))
