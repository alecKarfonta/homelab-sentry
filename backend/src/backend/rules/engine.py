"""Rule engine.

A rule is a small async class that consumes a normalized HttpEvent-like dict
and emits zero or more SignalPayload dicts. The engine reads from the `events`
stream, persists each event, runs every enabled rule, persists signals, and
publishes them to the `signals` stream.

Rule instances are stateless per-event; stateful rules persist counters in
`rule_state` (keyed by an opaque string, typically the client IP).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import HttpEvent, Rule, RuleState
from backend.redis_client import (
    GROUP_RULE_ENGINE,
    STREAM_EVENTS,
    STREAM_SIGNALS,
    decode_stream_payload,
    encode_stream_payload,
    ensure_consumer_groups,
    get_redis,
)


@dataclass
class EventPayload:
    """A normalized HTTP event, as carried on the `events` stream."""

    service_id: str
    client_ip: str
    method: str
    path: str
    path_normalized: str
    status: int
    bytes_sent: int
    user_agent: str
    referer: str | None
    ts: datetime
    http_event_id: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "EventPayload":
        ts_val = d.get("ts")
        ts = ts_val if isinstance(ts_val, datetime) else datetime.fromisoformat(str(ts_val))
        return cls(
            service_id=d["service_id"],
            client_ip=d["client_ip"],
            method=d.get("method", "GET"),
            path=d.get("path", "/"),
            path_normalized=d.get("path_normalized", d.get("path", "/")),
            status=int(d.get("status", 0)),
            bytes_sent=int(d.get("bytes_sent", 0)),
            user_agent=d.get("user_agent", ""),
            referer=d.get("referer"),
            ts=ts,
            http_event_id=d.get("http_event_id"),
            extra=d.get("extra", {}) or {},
        )


@dataclass
class SignalPayload:
    rule_id: str
    service_id: str
    severity: str
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)
    client_ip: str | None = None
    http_event_id: int | None = None
    auto_block: bool = False
    alert: bool = False
    ttl_hours: int = 24
    alert_key: str | None = None


class RuleBase:
    """Base class for detection rules. Subclasses implement `evaluate`."""

    slug: str = ""

    def __init__(self, rule_row: Rule) -> None:
        self.rule = rule_row

    @property
    def params(self) -> dict[str, Any]:
        return dict(self.rule.params or {})

    @property
    def severity(self) -> str:
        return str(self.rule.overrides.get("severity", self.rule.default_severity))

    @property
    def auto_block(self) -> bool:
        return bool(self.rule.overrides.get("auto_block", self.rule.default_auto_block))

    @property
    def alert(self) -> bool:
        return bool(self.rule.overrides.get("alert", self.rule.default_alert))

    @property
    def ttl_hours(self) -> int:
        return int(self.rule.overrides.get("ttl_hours", self.rule.default_ttl_hours))

    async def evaluate(
        self, event: EventPayload, session: AsyncSession
    ) -> list[SignalPayload]:
        raise NotImplementedError

    # --- helpers for stateful rules ---
    async def get_state(self, session: AsyncSession, key: str) -> dict[str, Any]:
        row = (
            await session.execute(
                select(RuleState).where(RuleState.rule_id == self.rule.id, RuleState.key == key)
            )
        ).scalar_one_or_none()
        return dict(row.state) if row else {}

    async def set_state(self, session: AsyncSession, key: str, state: dict[str, Any]) -> None:
        stmt = pg_insert(RuleState).values(
            rule_id=self.rule.id, key=key, state=state
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[RuleState.rule_id, RuleState.key],
            set_={"state": state, "updated_at": datetime.now(timezone.utc)},
        )
        await session.execute(stmt)


def make_signal(self_rule: RuleBase, event: EventPayload, **kw: Any) -> SignalPayload:
    base = dict(
        rule_id=str(self_rule.rule.id),
        service_id=event.service_id,
        client_ip=event.client_ip,
        http_event_id=event.http_event_id,
        severity=self_rule.severity,
        auto_block=self_rule.auto_block,
        alert=self_rule.alert,
        ttl_hours=self_rule.ttl_hours,
    )
    base.update(kw)
    return SignalPayload(**base)


async def load_rules(session: AsyncSession) -> dict[str, tuple[Rule, RuleBase]]:
    """Return slug → (rule_row, rule_instance) for all enabled rules."""
    from backend.rules.catalog import RULE_FACTORIES

    result = await session.execute(select(Rule).where(Rule.is_enabled.is_(True)))
    out: dict[str, tuple[Rule, RuleBase]] = {}
    for row in result.scalars().all():
        factory = RULE_FACTORIES.get(row.slug)
        if factory is None:
            continue
        out[str(row.id)] = (row, factory(row))
    return out


async def persist_event(session: AsyncSession, event: EventPayload) -> HttpEvent:
    """Insert an HttpEvent row and return it. Idempotent on (service, ts, ip, path)."""
    row = HttpEvent(
        ts=event.ts,
        service_id=uuid.UUID(event.service_id),
        client_ip=event.client_ip,
        method=event.method,
        path=event.path,
        path_normalized=event.path_normalized,
        status=event.status,
        bytes_sent=event.bytes_sent,
        user_agent=event.user_agent,
        referer=event.referer,
        xff_chain=list(event.extra.get("xff_chain", []) or []),
        extra=event.extra,
    )
    session.add(row)
    await session.flush()
    event.http_event_id = row.id
    return row


async def process_event(
    event: EventPayload,
    rules: dict[str, tuple[Rule, RuleBase]],
    session: AsyncSession,
) -> list[SignalPayload]:
    """Run all enabled rules against one event."""
    out: list[SignalPayload] = []
    for rule_id, (_row, instance) in rules.items():
        try:
            signals = await instance.evaluate(event, session)
        except Exception:  # pragma: no cover — defensive
            continue
        for sig in signals:
            sig.rule_id = rule_id
            out.append(sig)
    return out
