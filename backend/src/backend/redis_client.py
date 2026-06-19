"""Async Redis client + stream helpers.

Streams (per `docs/architecture.md`):
- `events`  — raw normalized HTTP events from ingest.
- `signals` — rule matches from the rule engine.
- `actions` — action jobs for the dispatcher.

Consumer groups:
- rule-engine       reads `events`
- action-dispatcher reads `signals`
"""

from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis, from_url

from backend.config import get_settings

_client: Redis | None = None

STREAM_EVENTS = "events"
STREAM_SIGNALS = "signals"
STREAM_ACTIONS = "actions"

GROUP_RULE_ENGINE = "rule-engine"
GROUP_ACTION_DISPATCHER = "action-dispatcher"


def get_redis() -> Redis:
    global _client
    if _client is None:
        _client = from_url(
            get_settings().redis_url,
            decode_responses=True,
            health_check_interval=30,
        )
    return _client


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
    _client = None


async def ensure_consumer_groups() -> None:
    """Idempotently create consumer groups. Safe to call on every worker start."""
    r = get_redis()
    for stream, group in [
        (STREAM_EVENTS, GROUP_RULE_ENGINE),
        (STREAM_SIGNALS, GROUP_ACTION_DISPATCHER),
    ]:
        try:
            await r.xgroup_create(stream, group, id="0", mkstream=True)
        except Exception as e:  # BUSYGROUP if already exists
            if "BUSYGROUP" not in str(e):
                raise


def encode_stream_payload(data: dict[str, Any]) -> dict[str, str]:
    """Redis streams want flat str→str fields. We JSON-encode under one key."""
    return {"payload": json.dumps(data, default=str)}


def decode_stream_payload(fields: dict[str, str]) -> dict[str, Any]:
    raw = fields.get("payload") or "{}"
    return json.loads(raw)
