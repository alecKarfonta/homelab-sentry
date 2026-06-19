"""Pydantic request/response schemas for the API.

These mirror the ORM models but decouple the public API shape from the DB.
The frontend treats these as the contract.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, IPvAnyAddress

Severity = Literal["info", "low", "medium", "high", "critical"]
BlockStatus = Literal["pending_apply", "active", "pending_remove", "expired", "failed"]
AlertStatus = Literal["firing", "resolved", "acknowledged", "suppressed"]


# ---------------------------------------------------------------------------
# Common
# ---------------------------------------------------------------------------


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Pagination(BaseModel):
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: "UserPublic"


class UserPublic(ORMModel):
    id: uuid.UUID
    email: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------


class ServicePublic(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    log_source_type: str
    enforcement_type: str
    color: str
    is_active: bool
    allow_paths: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Events / signals
# ---------------------------------------------------------------------------


class HttpEventPublic(ORMModel):
    id: int
    ts: datetime
    service_id: uuid.UUID
    client_ip: str
    method: str
    path: str
    path_normalized: str
    status: int
    bytes_sent: int
    user_agent: str
    user_agent_category: str
    referer: str | None = None


class SignalPublic(ORMModel):
    id: int
    ts: datetime
    rule_id: uuid.UUID
    service_id: uuid.UUID
    client_ip: str | None = None
    http_event_id: int | None = None
    severity: Severity
    message: str
    evidence: dict[str, Any]
    auto_block: bool


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------


class RulePublic(ORMModel):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    category: str
    default_severity: Severity
    default_auto_block: bool
    default_alert: bool
    default_ttl_hours: int
    params_schema: dict[str, Any]
    params: dict[str, Any]
    overrides: dict[str, Any] = Field(default_factory=dict)
    is_enabled: bool
    hits_24h: int = 0  # filled by the API layer; not stored on the rule row


class RuleUpdate(BaseModel):
    is_enabled: bool | None = None
    params: dict[str, Any] | None = None
    severity: Severity | None = None
    auto_block: bool | None = None
    alert: bool | None = None
    ttl_hours: int | None = Field(default=None, ge=0, le=24 * 365 * 5)


# ---------------------------------------------------------------------------
# Scans
# ---------------------------------------------------------------------------


ScanStatus = Literal["pending", "running", "completed", "failed", "cancelled"]
ScanCheckName = Literal["http_probe", "port_scan", "tls"]


class ScanRunPublic(ORMModel):
    id: uuid.UUID
    ts: datetime
    triggered_by: str
    triggered_by_user_id: uuid.UUID | None = None
    status: ScanStatus
    targets: list[str] = Field(default_factory=list)
    checks: list[str] = Field(default_factory=list)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    findings_count: int = 0
    targets_done: int = 0
    targets_total: int = 0
    last_error: str | None = None


class ScanFindingPublic(ORMModel):
    id: uuid.UUID
    run_id: uuid.UUID
    ts: datetime
    target: str
    check: str
    severity: Severity
    title: str
    detail: str
    evidence: dict[str, Any]


class ScanTriggerRequest(BaseModel):
    targets: list[str] | None = Field(
        default=None, description="Defaults to derived service targets if omitted"
    )
    checks: list[ScanCheckName] | None = Field(
        default=None, description="Defaults to all checks if omitted"
    )


def validate_params_against_schema(
    params: dict[str, Any], schema: dict[str, Any]
) -> None:
    """Light type validation against `params_schema.properties[].type`.

    Heavyweight schema validation (jsonschema) is intentionally avoided in v1
    to dodge an extra dep. We catch the common foot-guns: wrong primitive type,
    non-numeric where integer expected, below declared minimum / above maximum.
    """
    props = (schema or {}).get("properties") or {}
    type_map = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    for key, value in params.items():
        spec = props.get(key)
        if spec is None:
            continue  # unknown keys are tolerated (forward-compat with new params)
        expected = spec.get("type")
        if expected not in type_map:
            continue
        py_type = type_map[expected]
        # Booleans are ints in Python; don't let `True` satisfy an integer check.
        if expected == "integer" and isinstance(value, bool):
            raise ValueError(f"param '{key}' must be an integer")
        if not isinstance(value, py_type):
            raise ValueError(f"param '{key}' must be {expected}, got {type(value).__name__}")
        if expected == "integer" or expected == "number":
            mn = spec.get("minimum")
            mx = spec.get("maximum")
            if mn is not None and value < mn:
                raise ValueError(f"param '{key}' must be >= {mn}")
            if mx is not None and value > mx:
                raise ValueError(f"param '{key}' must be <= {mx}")
        if expected == "array":
            item_type = (spec.get("items") or {}).get("type")
            if item_type == "string":
                for i, v in enumerate(value):
                    if not isinstance(v, str):
                        raise ValueError(f"param '{key}[{i}]' must be string")


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------


class BlockCreate(BaseModel):
    ip: str = Field(description="IPv4/IPv6 address")
    service_ids: list[uuid.UUID] = Field(default_factory=list)
    everywhere: bool = Field(default=False, description="Apply to all services")
    ttl_hours: int | None = None
    reason: str = Field(default="manual", min_length=1)


class BlockPublic(ORMModel):
    id: uuid.UUID
    client_ip: str
    service_id: uuid.UUID
    reason: str
    source: str
    severity: Severity
    status: BlockStatus
    rule_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime
    expires_at: datetime | None = None
    applied_at: datetime | None = None
    removed_at: datetime | None = None
    last_error: str | None = None
    last_retry_at: datetime | None = None


class BlockStatusUpdate(BaseModel):
    status: BlockStatus


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------


class AlertPublic(ORMModel):
    id: uuid.UUID
    ts: datetime
    alert_key: str
    rule_id: uuid.UUID | None = None
    severity: Severity
    title: str
    body: str
    signal_ids: list[int] = Field(default_factory=list)
    client_ip: str | None = None
    service_id: uuid.UUID | None = None
    status: AlertStatus
    acknowledged_by: uuid.UUID | None = None
    acknowledged_at: datetime | None = None
    first_signal_ts: datetime | None = None
    last_signal_ts: datetime | None = None


class AlertAck(BaseModel):
    pass  # acks don't take a body; placeholder for symmetry


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


class AuditLogPublic(ORMModel):
    id: int
    ts: datetime
    actor_user_id: uuid.UUID | None = None
    actor_kind: str
    action: str
    target_type: str
    target_id: str
    before: dict[str, Any]
    after: dict[str, Any]
    request_ip: str | None = None
    correlation_id: uuid.UUID | None = None


# ---------------------------------------------------------------------------
# Overview aggregates
# ---------------------------------------------------------------------------


class OverviewStats(BaseModel):
    events_24h: int
    signals_24h: int
    active_blocks: int
    firing_alerts: int
    pending_blocks: int
    health_score: int = Field(ge=0, le=100)
    enforcement_lag_p95_seconds: float | None = None


class TimeBucket(BaseModel):
    ts: datetime
    count: int


class AttackerRow(BaseModel):
    client_ip: str
    hits: int
    signals: int
    severity_max: Severity | None = None
    last_seen: datetime
    blocked: bool


class AttackCategorySlice(BaseModel):
    category: str
    count: int


class ServiceHealth(BaseModel):
    service_id: uuid.UUID
    name: str
    color: str
    is_active: bool
    events_1h: int
    blocks: int
    last_reload_ok: bool | None = None
    last_error: str | None = None


# ---------------------------------------------------------------------------
# Generic
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded", "down"]
    database: bool
    redis: bool
    version: str = "0.1.0"


class SystemInfoResponse(BaseModel):
    """Non-secret system config the UI needs to render correctly.

    `allowlist_networks` is used by the Attackers page to split external
    attackers from internal/allowlisted traffic (localhost, LAN, VPN).
    """

    allowlist_networks: list[str] = Field(default_factory=list)
    retention_days: int
    block_default_ttl_hours: int


class ErrorResponse(BaseModel):
    detail: str
    code: str | None = None


# ---------------------------------------------------------------------------
# Analytics — rich visualization endpoints
# ---------------------------------------------------------------------------


class SeverityTimeBucket(BaseModel):
    """One time bucket with per-severity counts.

    Used for stacked-by-severity area charts.
    """

    ts: datetime
    info: int = 0
    low: int = 0
    medium: int = 0
    high: int = 0
    critical: int = 0


class HourDayHeatCell(BaseModel):
    """One cell of an hour-of-day × day-of-week heatmap."""

    day_of_week: int = Field(ge=0, le=6)  # 0=Mon
    hour: int = Field(ge=0, le=23)
    count: int


class AlertsOverTimeBucket(BaseModel):
    ts: datetime
    firing: int = 0
    acknowledged: int = 0
    resolved: int = 0


class ServiceTrafficPoint(BaseModel):
    """Per-service traffic for comparison charts."""

    service_id: uuid.UUID
    name: str
    color: str
    ts: datetime
    count: int


class AttackerLeaderRow(BaseModel):
    """Leaderboard row — used for horizontal-bar top-N lists."""

    client_ip: str
    hits: int
    signals: int
    severity_max: Severity | None = None
    blocked: bool
    last_seen: datetime


class AttackCategoryOverTimeCell(BaseModel):
    """Per-category × time bucket — for stacked-by-category area charts."""

    ts: datetime
    category: str
    count: int


class StatusBreakdown(BaseModel):
    """HTTP-status-class distribution (2xx/3xx/4xx/5xx) for traffic charts."""

    cls: str  # "2xx", "3xx", "4xx", "5xx"
    count: int
    pct: float


class GeoRow(BaseModel):
    """Top countries by signal volume (no geo-IP enrichment yet, this is for
    when client_ip_country gets populated — works against whatever is there)."""

    country: str
    count: int


TokenResponse.model_rebuild()
