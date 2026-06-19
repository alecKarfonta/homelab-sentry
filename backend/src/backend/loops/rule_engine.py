"""Rule-engine consumer loop.

Reads from the `events` stream (consumer group `rule-engine`), persists each
event, runs every enabled rule, persists signals, publishes signals to the
`signals` stream, and broadcasts to WebSocket clients.

Backpressure rule (per docs/architecture.md §Backpressure): ingest always
advances; if rule eval falls behind, ingest is unaffected and the UI surfaces
the lag. We use consumer groups so a separate process can be added later.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

from sqlalchemy import select

from backend.db import session_scope
from backend.logging import get_logger
from backend.models import Signal as SignalRow
from backend.redis_client import (
    GROUP_RULE_ENGINE,
    STREAM_EVENTS,
    STREAM_SIGNALS,
    decode_stream_payload,
    encode_stream_payload,
    ensure_consumer_groups,
    get_redis,
)
from backend.rules import (
    EventPayload,
    load_rules,
    persist_event,
    process_event,
)
from backend.ws import get_global_hub

CONSUMER_NAME = "rule-engine-0"
BATCH_SIZE = 100
IDLE_BLOCK_MS = 1000


async def _broadcast_signal(sig_dict: dict[str, Any]) -> None:
    hub = get_global_hub()
    await hub.broadcast({"type": "signal", **sig_dict})


async def _broadcast_event(evt_dict: dict[str, Any]) -> None:
    hub = get_global_hub()
    await hub.broadcast({"type": "event", **evt_dict})


async def run_rule_engine(stop_event: asyncio.Event) -> None:
    log = get_logger("rule_engine")
    redis = get_redis()
    await ensure_consumer_groups()

    # Cache rule instances, refresh every minute in case the table was edited.
    rules_cache: dict[str, Any] = {}
    cache_age = 0.0

    log.info("rule_engine_started", consumer=CONSUMER_NAME)
    while not stop_event.is_set():
        if not rules_cache or cache_age > 60.0:
            async with session_scope() as session:
                rules_cache = await load_rules(session)
            cache_age = 0.0
            log.info("rule_engine_rules_loaded", count=len(rules_cache))

        try:
            resp = await redis.xreadgroup(
                GROUP_RULE_ENGINE,
                CONSUMER_NAME,
                {STREAM_EVENTS: ">"},
                count=BATCH_SIZE,
                block=IDLE_BLOCK_MS,
            )
        except Exception as e:  # pragma: no cover
            log.error("rule_engine_xreadgroup_failed", error=str(e))
            await asyncio.sleep(1)
            continue

        cache_age += IDLE_BLOCK_MS / 1000.0
        if not resp:
            continue

        for _stream, messages in resp:
            for msg_id, fields in messages:
                payload = decode_stream_payload(fields)
                event = EventPayload.from_dict(payload)

                try:
                    async with session_scope() as session:
                        # Persist the event.
                        event_row = await persist_event(session, event)
                        event_dict = {
                            "id": event_row.id,
                            "ts": event_row.ts.isoformat(),
                            "service_id": str(event_row.service_id),
                            "client_ip": event_row.client_ip,
                            "method": event_row.method,
                            "path": event_row.path,
                            "status": event_row.status,
                            "user_agent": event_row.user_agent,
                        }
                        # Evaluate rules.
                        signals = await process_event(event, rules_cache, session)
                        signal_ids: list[int] = []
                        signal_dicts: list[dict[str, Any]] = []
                        for sig in signals:
                            row = SignalRow(
                                ts=event_row.ts,
                                rule_id=uuid.UUID(sig.rule_id),
                                service_id=uuid.UUID(sig.service_id),
                                client_ip=sig.client_ip,
                                http_event_id=sig.http_event_id,
                                severity=sig.severity,
                                message=sig.message,
                                evidence=sig.evidence,
                                auto_block=sig.auto_block,
                                alert_key=sig.alert_key,
                            )
                            session.add(row)
                            await session.flush()
                            signal_ids.append(row.id)
                            d = {
                                "id": row.id,
                                "ts": row.ts.isoformat(),
                                "rule_id": str(row.rule_id),
                                "service_id": str(row.service_id),
                                "client_ip": row.client_ip,
                                "http_event_id": row.http_event_id,
                                "severity": row.severity,
                                "message": row.message,
                                "evidence": row.evidence,
                                "auto_block": row.auto_block,
                                "alert_key": row.alert_key,
                            }
                            signal_dicts.append(d)
                        # Commit signals before publishing, so downstream
                        # consumers see a consistent DB state.
                except Exception as e:  # pragma: no cover
                    log.error("rule_engine_event_failed", error=str(e), event_id=event.http_event_id)
                    # Re-deliver later by not acking.
                    continue

                # Publish to signals stream + WebSocket.
                for d in signal_dicts:
                    try:
                        await redis.xadd(STREAM_SIGNALS, encode_stream_payload(d))
                    except Exception as e:  # pragma: no cover
                        log.error("rule_engine_xadd_failed", error=str(e))
                try:
                    await _broadcast_event(event_dict)
                except Exception:
                    pass
                for d in signal_dicts:
                    try:
                        await _broadcast_signal(d)
                    except Exception:
                        pass

                try:
                    await redis.xack(STREAM_EVENTS, GROUP_RULE_ENGINE, msg_id)
                except Exception as e:  # pragma: no cover
                    log.error("rule_engine_xack_failed", error=str(e))
