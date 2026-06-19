"""ORM models — mirrors `docs/data-model.md` exactly.

Tables: services, http_events, rules, rule_state, signals, ip_blocks, alerts,
users, api_tokens, audit_log.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base, id_uuid_column, ts_column, utcnow


class Service(Base):
    __tablename__ = "services"

    id: Mapped[uuid.UUID] = id_uuid_column()
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    log_source_type: Mapped[str] = mapped_column(Text, nullable=False)
    log_source_config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    enforcement_type: Mapped[str] = mapped_column(Text, nullable=False, default="none")
    enforcement_config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    color: Mapped[str] = mapped_column(Text, default="#2962FF")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_paths: Mapped[list[str]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = ts_column()
    updated_at: Mapped[datetime] = ts_column()

    __table_args__ = (Index("ix_services_name", "name"),)


class HttpEvent(Base):
    """One normalized HTTP request. Plain table in v1; becomes a hypertable in v2."""

    __tablename__ = "http_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        index=True,
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )
    client_ip: Mapped[str] = mapped_column(INET, nullable=False)
    client_ip_country: Mapped[str | None] = mapped_column(Text, nullable=True)
    method: Mapped[str] = mapped_column(Text, nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    path_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    bytes_sent: Mapped[int] = mapped_column(Integer, default=0)
    user_agent: Mapped[str] = mapped_column(Text, default="")
    user_agent_category: Mapped[str] = mapped_column(Text, default="unknown")
    referer: Mapped[str | None] = mapped_column(Text, nullable=True)
    xff_chain: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    extra: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    __table_args__ = (
        Index("ix_http_events_service_ts", "service_id", "ts"),
        Index("ix_http_events_client_ip_ts", "client_ip", "ts"),
    )


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[uuid.UUID] = id_uuid_column()
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(Text, nullable=False)
    default_severity: Mapped[str] = mapped_column(Text, nullable=False, default="medium")
    default_auto_block: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_alert: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_ttl_hours: Mapped[int] = mapped_column(Integer, default=24)
    params_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    overrides: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = ts_column()
    updated_at: Mapped[datetime] = ts_column()


class RuleState(Base):
    """Per-rule persistent working state keyed by an opaque key (usually 'ip:<addr>')."""

    __tablename__ = "rule_state"

    rule_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rules.id", ondelete="CASCADE"),
        primary_key=True,
    )
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    updated_at: Mapped[datetime] = ts_column()


class Signal(Base):
    """Every rule match."""

    __tablename__ = "signals"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    rule_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rules.id", ondelete="RESTRICT"),
        nullable=False,
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )
    client_ip: Mapped[str | None] = mapped_column(INET, nullable=True)
    http_event_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    auto_block: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    alert_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_signals_client_ip_ts", "client_ip", "ts"),
        Index("ix_signals_rule_ts", "rule_id", "ts"),
        Index("ix_signals_severity_ts", "severity", "ts"),
    )


class IpBlock(Base):
    """The source of truth for what's blocked, where, by whom, since when."""

    __tablename__ = "ip_blocks"

    id: Mapped[uuid.UUID] = id_uuid_column()
    client_ip: Mapped[str] = mapped_column(INET, nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(Text, default="")
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("rules.id", ondelete="SET NULL"),
        nullable=True,
    )
    source: Mapped[str] = mapped_column(Text, default="manual", nullable=False)
    severity: Mapped[str] = mapped_column(Text, default="medium")
    status: Mapped[str] = mapped_column(Text, default="pending_apply", nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = ts_column()
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        # One active/pending block per (ip, service). Partial unique index —
        # UniqueConstraint doesn't accept postgresql_where in SQLAlchemy 2.x,
        # so we use Index(..., unique=True, postgresql_where=...) instead.
        Index(
            "uq_ip_blocks_active_per_service",
            "client_ip",
            "service_id",
            unique=True,
            postgresql_where=text("status IN ('pending_apply', 'active')"),
        ),
        Index("ix_ip_blocks_status", "status"),
        Index("ix_ip_blocks_client_ip", "client_ip"),
    )


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[uuid.UUID] = id_uuid_column()
    ts: Mapped[datetime] = ts_column()
    alert_key: Mapped[str] = mapped_column(Text, nullable=False)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("rules.id", ondelete="SET NULL"),
        nullable=True,
    )
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, default="")
    signal_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), default=list)
    client_ip: Mapped[str | None] = mapped_column(INET, nullable=True)
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(Text, default="firing", nullable=False)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_signal_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_signal_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notification_state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    __table_args__ = (
        # Partial unique index — one firing alert per alert_key. Implemented
        # as Index (not UniqueConstraint) for postgresql_where support.
        Index(
            "uq_alerts_firing_per_key",
            "alert_key",
            unique=True,
            postgresql_where=text("status = 'firing'"),
        ),
        Index("ix_alerts_status_ts", "status", "ts"),
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = id_uuid_column()
    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    password_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    role: Mapped[str] = mapped_column(Text, default="admin", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = ts_column()
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApiToken(Base):
    __tablename__ = "api_tokens"

    id: Mapped[uuid.UUID] = id_uuid_column()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, default="")
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = ts_column()

    user: Mapped[User] = relationship("User", lazy="joined")


class AuditLog(Base):
    """Append-only record of every state-changing action."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = ts_column()
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_kind: Mapped[str] = mapped_column(Text, default="system", nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[str] = mapped_column(Text, default="")
    before: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    after: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    request_ip: Mapped[str | None] = mapped_column(INET, nullable=True)
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)

    __table_args__ = (Index("ix_audit_log_action_ts", "action", "ts"),)


class ScanRun(Base):
    """A scan run — covers a set of targets with a set of checks."""

    __tablename__ = "scan_runs"

    id: Mapped[uuid.UUID] = id_uuid_column()
    ts: Mapped[datetime] = ts_column()
    triggered_by: Mapped[str] = mapped_column(Text, nullable=False)  # "schedule" | "manual"
    triggered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="pending"
    )  # pending, running, completed, failed, cancelled
    targets: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)  # e.g. ["stockastic.us"]
    checks: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)  # ["http_probe","port_scan","tls"]
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    findings_count: Mapped[int] = mapped_column(Integer, default=0)
    targets_done: Mapped[int] = mapped_column(Integer, default=0)
    targets_total: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (Index("ix_scan_runs_ts", "ts"),)


class ScanFinding(Base):
    """One finding from a scan run."""

    __tablename__ = "scan_findings"

    id: Mapped[uuid.UUID] = id_uuid_column()
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scan_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    ts: Mapped[datetime] = ts_column()
    target: Mapped[str] = mapped_column(Text, nullable=False)  # "stockastic.us" or "host:port"
    check: Mapped[str] = mapped_column(Text, nullable=False)  # http_probe | port_scan | tls
    severity: Mapped[str] = mapped_column(Text, nullable=False)  # info | low | medium | high | critical
    title: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    __table_args__ = (
        Index("ix_scan_findings_run", "run_id"),
        Index("ix_scan_findings_severity", "severity"),
    )


# Convenience import target for "from backend.models import X"
__all__ = [
    "Alert",
    "ApiToken",
    "AuditLog",
    "HttpEvent",
    "IpBlock",
    "Rule",
    "RuleState",
    "ScanFinding",
    "ScanRun",
    "Service",
    "Signal",
    "User",
]
