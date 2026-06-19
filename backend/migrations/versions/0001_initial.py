"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-06-19
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # services
    op.create_table(
        "services",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.Text, nullable=False, unique=True),
        sa.Column("description", sa.Text),
        sa.Column("log_source_type", sa.Text, nullable=False),
        sa.Column("log_source_config", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("enforcement_type", sa.Text, nullable=False, server_default="none"),
        sa.Column("enforcement_config", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("color", sa.Text, nullable=False, server_default="#2962FF"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("allow_paths", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_services_name", "services", ["name"])

    # http_events
    op.create_table(
        "http_events",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("service_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("services.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("client_ip", postgresql.INET, nullable=False),
        sa.Column("client_ip_country", sa.Text),
        sa.Column("method", sa.Text, nullable=False),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("path_normalized", sa.Text, nullable=False),
        sa.Column("status", sa.SmallInteger, nullable=False),
        sa.Column("bytes_sent", sa.Integer, nullable=False, server_default="0"),
        sa.Column("user_agent", sa.Text, nullable=False, server_default=""),
        sa.Column("user_agent_category", sa.Text, nullable=False, server_default="unknown"),
        sa.Column("referer", sa.Text),
        sa.Column("xff_chain", postgresql.ARRAY(sa.Text), nullable=False, server_default="{}"),
        sa.Column("extra", postgresql.JSONB, nullable=False, server_default="{}"),
    )
    op.create_index("ix_http_events_ts", "http_events", ["ts"])
    op.create_index("ix_http_events_service_ts", "http_events", ["service_id", "ts"])
    op.create_index("ix_http_events_client_ip_ts", "http_events", ["client_ip", "ts"])

    # rules
    op.create_table(
        "rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("slug", sa.Text, nullable=False, unique=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("default_severity", sa.Text, nullable=False, server_default="medium"),
        sa.Column("default_auto_block", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("default_alert", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("default_ttl_hours", sa.Integer, nullable=False, server_default="24"),
        sa.Column("params_schema", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("params", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("is_enabled", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("source_version", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # rule_state
    op.create_table(
        "rule_state",
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("key", sa.Text, primary_key=True),
        sa.Column("state", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # users
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.Text, nullable=False, unique=True),
        sa.Column("password_hash", sa.LargeBinary, nullable=False),
        sa.Column("role", sa.Text, nullable=False, server_default="admin"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
    )

    # api_tokens
    op.create_table(
        "api_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.Text, nullable=False, unique=True),
        sa.Column("name", sa.Text, nullable=False, server_default=""),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # signals
    op.create_table(
        "signals",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("service_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("services.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("client_ip", postgresql.INET),
        sa.Column("http_event_id", sa.BigInteger),
        sa.Column("severity", sa.Text, nullable=False),
        sa.Column("message", sa.Text, nullable=False, server_default=""),
        sa.Column("evidence", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("auto_block", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("alert_key", sa.Text),
    )
    op.create_index("ix_signals_ts", "signals", ["ts"])
    op.create_index("ix_signals_client_ip_ts", "signals", ["client_ip", "ts"])
    op.create_index("ix_signals_rule_ts", "signals", ["rule_id", "ts"])
    op.create_index("ix_signals_severity_ts", "signals", ["severity", "ts"])

    # ip_blocks
    op.create_table(
        "ip_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("client_ip", postgresql.INET, nullable=False),
        sa.Column("service_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("services.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.Text, nullable=False, server_default=""),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="SET NULL")),
        sa.Column("source", sa.Text, nullable=False, server_default="manual"),
        sa.Column("severity", sa.Text, nullable=False, server_default="medium"),
        sa.Column("status", sa.Text, nullable=False, server_default="pending_apply"),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
        sa.Column("removed_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text),
        sa.Column("last_retry_at", sa.DateTime(timezone=True)),
    )
    # Partial unique index — one active/pending block per (ip, service).
    # Implemented as an index (not UniqueConstraint) because SQLAlchemy 2.x
    # only accepts postgresql_where on Index, not UniqueConstraint.
    op.create_index(
        "uq_ip_blocks_active_per_service",
        "ip_blocks",
        ["client_ip", "service_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending_apply', 'active')"),
    )
    op.create_index("ix_ip_blocks_status", "ip_blocks", ["status"])
    op.create_index("ix_ip_blocks_client_ip", "ip_blocks", ["client_ip"])

    # alerts
    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("alert_key", sa.Text, nullable=False),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="SET NULL")),
        sa.Column("severity", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("body", sa.Text, nullable=False, server_default=""),
        sa.Column("signal_ids", postgresql.ARRAY(sa.BigInteger), nullable=False, server_default="{}"),
        sa.Column("client_ip", postgresql.INET),
        sa.Column("service_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("services.id", ondelete="SET NULL")),
        sa.Column("status", sa.Text, nullable=False, server_default="firing"),
        sa.Column("acknowledged_by", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("first_signal_ts", sa.DateTime(timezone=True)),
        sa.Column("last_signal_ts", sa.DateTime(timezone=True)),
        sa.Column("notification_state", postgresql.JSONB, nullable=False, server_default="{}"),
    )
    # Partial unique index — one firing alert per alert_key.
    op.create_index(
        "uq_alerts_firing_per_key",
        "alerts",
        ["alert_key"],
        unique=True,
        postgresql_where=sa.text("status = 'firing'"),
    )
    op.create_index("ix_alerts_status_ts", "alerts", ["status", "ts"])

    # audit_log
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("actor_kind", sa.Text, nullable=False, server_default="system"),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("target_type", sa.Text, nullable=False),
        sa.Column("target_id", sa.Text, nullable=False, server_default=""),
        sa.Column("before", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("after", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("request_ip", postgresql.INET),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True)),
    )
    op.create_index("ix_audit_log_action_ts", "audit_log", ["action", "ts"])


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_index("ix_alerts_status_ts", table_name="alerts")
    op.drop_table("alerts")
    op.drop_index("ix_ip_blocks_client_ip", table_name="ip_blocks")
    op.drop_index("ix_ip_blocks_status", table_name="ip_blocks")
    op.drop_table("ip_blocks")
    op.drop_index("ix_signals_severity_ts", table_name="signals")
    op.drop_index("ix_signals_rule_ts", table_name="signals")
    op.drop_index("ix_signals_client_ip_ts", table_name="signals")
    op.drop_index("ix_signals_ts", table_name="signals")
    op.drop_table("signals")
    op.drop_table("api_tokens")
    op.drop_table("users")
    op.drop_table("rule_state")
    op.drop_table("rules")
    op.drop_index("ix_http_events_client_ip_ts", table_name="http_events")
    op.drop_index("ix_http_events_service_ts", table_name="http_events")
    op.drop_index("ix_http_events_ts", table_name="http_events")
    op.drop_table("http_events")
    op.drop_index("ix_services_name", table_name="services")
    op.drop_table("services")
