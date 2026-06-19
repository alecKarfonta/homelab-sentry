"""Admin CLI.

Subcommands:
  block  <ip> [--services a,b | --everywhere] [--ttl N] [--reason ...]
  unblock <ip> [--service ID]
  bootstrap            # force-run first-run bootstrap
  retention enforce    # one-shot retention sweep
  migrate              # apply alembic migrations to head
"""

from __future__ import annotations

import argparse
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update

from backend.bootstrap import run_first_run_bootstrap
from backend.config import get_settings
from backend.db import dispose_engine, session_scope
from backend.logging import configure_logging, get_logger
from backend.models import HttpEvent, IpBlock, Service


async def cmd_block(args: argparse.Namespace) -> int:
    settings = get_settings()
    if settings.is_allowlisted(args.ip):
        print(f"error: {args.ip} is allowlisted")
        return 1
    ttl = args.ttl or settings.block_default_ttl_hours
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl)
    async with session_scope() as session:
        services = (
            await session.execute(select(Service).where(Service.is_active.is_(True)))
        ).scalars().all()
        if args.everywhere:
            targets = services
        else:
            wanted = {uuid.UUID(x) for x in args.services.split(",") if x.strip()}
            targets = [s for s in services if s.id in wanted]
        if not targets:
            print("error: no matching services")
            return 2
        for svc in targets:
            existing_q = select(IpBlock).where(
                IpBlock.client_ip == args.ip,
                IpBlock.service_id == svc.id,
                IpBlock.status.in_(["pending_apply", "active"]),
            )
            existing = (await session.execute(existing_q)).scalar_one_or_none()
            if existing is not None:
                existing.expires_at = expires_at
                existing.reason = args.reason
                existing.status = "pending_apply"
                existing.severity = "high"
                print(f"updated block on {svc.name}: {args.ip}")
            else:
                session.add(
                    IpBlock(
                        client_ip=args.ip,
                        service_id=svc.id,
                        reason=args.reason,
                        source="manual",
                        severity="high",
                        status="pending_apply",
                        expires_at=expires_at,
                    )
                )
                print(f"created block on {svc.name}: {args.ip}")
    return 0


async def cmd_unblock(args: argparse.Namespace) -> int:
    async with session_scope() as session:
        q = select(IpBlock).where(
            IpBlock.client_ip == args.ip,
            IpBlock.status.in_(["pending_apply", "active", "failed"]),
        )
        if args.service:
            q = q.where(IpBlock.service_id == uuid.UUID(args.service))
        rows = (await session.execute(q)).scalars().all()
        if not rows:
            print(f"no active blocks for {args.ip}")
            return 0
        now = datetime.now(timezone.utc)
        for r in rows:
            r.status = "pending_remove"
            r.removed_at = now
        print(f"scheduled removal of {len(rows)} block(s) for {args.ip}")
    return 0


async def cmd_bootstrap(args: argparse.Namespace) -> int:
    await run_first_run_bootstrap()
    print("bootstrap complete")
    return 0


async def cmd_retention(args: argparse.Namespace) -> int:
    settings = get_settings()
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.event_retention_days)
    async with session_scope() as session:
        result = await session.execute(delete(HttpEvent).where(HttpEvent.ts < cutoff))
        print(f"deleted {result.rowcount or 0} events older than {settings.event_retention_days}d")
    return 0


async def cmd_migrate(args: argparse.Namespace) -> int:
    # Apply alembic to head.
    from alembic.config import Config
    from alembic import command
    import os

    cfg = Config()
    here = os.path.dirname(os.path.abspath(__file__))
    # Walk up to find the migrations dir.
    candidates = [
        os.path.join(here, "..", "..", "migrations"),  # src/backend -> backend/migrations
        os.path.join(here, "migrations"),               # backend/migrations
        "/app/backend/migrations",                       # container default
    ]
    script_location = next((c for c in candidates if os.path.isdir(c)), candidates[0])
    cfg.set_main_option("script_location", os.path.abspath(script_location))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url.replace(
        "postgresql+asyncpg://", "postgresql://"
    ))
    command.upgrade(cfg, "head")
    print("migrations applied")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sentry-cli", description="Homelab Sentry admin CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("block", help="Block an IP")
    b.add_argument("ip")
    b.add_argument("--services", default="", help="comma-separated service IDs")
    b.add_argument("--everywhere", action="store_true")
    b.add_argument("--ttl", type=int, default=None)
    b.add_argument("--reason", default="manual")
    b.set_defaults(func=cmd_block)

    u = sub.add_parser("unblock", help="Unblock an IP")
    u.add_argument("ip")
    u.add_argument("--service", default=None, help="service ID (omit = all)")
    u.set_defaults(func=cmd_unblock)

    bs = sub.add_parser("bootstrap", help="Force-run first-run bootstrap")
    bs.set_defaults(func=cmd_bootstrap)

    rt = sub.add_parser("retention", help="Retention operations")
    rt_sub = rt.add_subparsers(dest="subcmd", required=True)
    rt_enforce = rt_sub.add_parser("enforce", help="One-shot retention sweep")
    rt_enforce.set_defaults(func=cmd_retention)

    mig = sub.add_parser("migrate", help="Apply alembic migrations")
    mig.set_defaults(func=cmd_migrate)
    return p


async def _dispatch(args: argparse.Namespace) -> int:
    func = args.func
    return await func(args)


def main() -> None:
    configure_logging()
    parser = build_parser()
    args = parser.parse_args()
    try:
        rc = asyncio.run(_dispatch(args))
    finally:
        asyncio.run(dispose_engine())
    raise SystemExit(rc)
