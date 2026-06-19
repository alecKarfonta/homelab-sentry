"""scan_runs + scan_findings

Revision ID: 0003_scan_tables
Revises: 0002_rule_overrides
Create Date: 2026-06-19
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_scan_tables"
down_revision: Union[str, None] = "0002_rule_overrides"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "scan_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("triggered_by", sa.Text, nullable=False),
        sa.Column("triggered_by_user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("status", sa.Text, nullable=False, server_default="pending"),
        sa.Column("targets", postgresql.ARRAY(sa.Text), nullable=False, server_default="{}"),
        sa.Column("checks", postgresql.ARRAY(sa.Text), nullable=False, server_default="{}"),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("findings_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("targets_done", sa.Integer, nullable=False, server_default="0"),
        sa.Column("targets_total", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text),
    )
    op.create_index("ix_scan_runs_ts", "scan_runs", ["ts"])

    op.create_table(
        "scan_findings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("run_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("scan_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("target", sa.Text, nullable=False),
        sa.Column("check", sa.Text, nullable=False),
        sa.Column("severity", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("detail", sa.Text, nullable=False, server_default=""),
        sa.Column("evidence", postgresql.JSONB, nullable=False, server_default="{}"),
    )
    op.create_index("ix_scan_findings_run", "scan_findings", ["run_id"])
    op.create_index("ix_scan_findings_severity", "scan_findings", ["severity"])


def downgrade() -> None:
    op.drop_index("ix_scan_findings_severity", table_name="scan_findings")
    op.drop_index("ix_scan_findings_run", table_name="scan_findings")
    op.drop_table("scan_findings")
    op.drop_index("ix_scan_runs_ts", table_name="scan_runs")
    op.drop_table("scan_runs")
