"""First-run bootstrap.

- Creates the admin user from `SENTRY_ADMIN_EMAIL` / `SENTRY_ADMIN_PASSWORD` if
  no users exist.
- Seeds the default rules (3 v1 rules) into the `rules` table.
- Syncs `config/services.yaml` into the `services` table.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from backend.auth import hash_password
from backend.config import get_settings, load_services_config
from backend.db import session_scope
from backend.logging import get_logger
from backend.models import Rule, Service, User
from backend.rules.catalog import DEFAULT_RULES


async def run_first_run_bootstrap() -> None:
    settings = get_settings()
    log = get_logger("bootstrap")

    async with session_scope() as session:
        # 1. Admin user
        user_count = (
            await session.execute(select(User).limit(1))
        ).scalar_one_or_none()
        if user_count is None and settings.sentry_admin_email and settings.sentry_admin_password:
            user = User(
                email=settings.sentry_admin_email.lower(),
                password_hash=hash_password(settings.sentry_admin_password),
                role="admin",
                is_active=True,
            )
            session.add(user)
            log.info("admin_user_created", email=user.email)

        # 2. Services from config (v1: sync-on-start)
        configured = load_services_config()
        if configured:
            for spec in configured:
                name = spec.get("name")
                if not name:
                    continue
                existing = (
                    await session.execute(select(Service).where(Service.name == name))
                ).scalar_one_or_none()
                log_src = spec.get("log_source", {}) or {}
                enf = spec.get("enforcement", {}) or {}
                fields = dict(
                    description=spec.get("description"),
                    log_source_type=log_src.get("type", "nginx_file"),
                    log_source_config=log_src,
                    enforcement_type=enf.get("type", "none"),
                    enforcement_config=enf,
                    color=spec.get("color", "#2962FF"),
                    is_active=bool(spec.get("is_active", True)),
                    allow_paths=list(spec.get("allow_paths", [])),
                )
                if existing is None:
                    session.add(Service(name=name, **fields))
                    log.info("service_added", name=name)
                else:
                    for k, v in fields.items():
                        setattr(existing, k, v)
                    existing.updated_at = datetime.now(timezone.utc)

        # 3. Rules
        for rule_def in DEFAULT_RULES:
            existing = (
                await session.execute(select(Rule).where(Rule.slug == rule_def["slug"]))
            ).scalar_one_or_none()
            if existing is None:
                session.add(Rule(**rule_def))
                log.info("rule_added", slug=rule_def["slug"])
            else:
                # Don't clobber user-tunable params, just refresh metadata.
                existing.name = rule_def["name"]
                existing.description = rule_def["description"]
                existing.category = rule_def["category"]
                existing.default_severity = rule_def["default_severity"]
                existing.default_auto_block = rule_def["default_auto_block"]
                existing.default_alert = rule_def["default_alert"]
                existing.default_ttl_hours = rule_def["default_ttl_hours"]
                existing.params_schema = rule_def["params_schema"]
                if not existing.params:
                    existing.params = rule_def["params"]
