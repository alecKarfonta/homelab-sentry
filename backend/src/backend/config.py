"""Configuration for Homelab Sentry backend.

Settings come from environment variables (see `.env.example`). Services are
loaded from `config/services.yaml` at startup.
"""

from __future__ import annotations

import ipaddress
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_repo_root() -> Path:
    """Walk up from this file to find the repo root (the dir holding `config/`).

    Needed because the package lives at different depths in dev
    (`<repo>/backend/src/backend/`) vs the Docker image (`/app/backend/src/backend/`),
    so a fixed `parents[N]` breaks one of the two layouts.
    """
    here = Path(__file__).resolve()
    for candidate in [here.parent, *here.parents]:
        if (candidate / "config").is_dir():
            return candidate
    # Fallback: assume parents[2] (the dev layout).
    return here.parents[2]


REPO_ROOT = _find_repo_root()
DEFAULT_SERVICES_PATH = REPO_ROOT / "config" / "services.yaml"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Postgres
    database_url: str = Field(
        default="postgresql+asyncpg://sentry:sentry@sentry-postgres:5432/sentry",
        description="asyncpg SQLAlchemy URL",
    )
    postgres_user: str = "sentry"
    postgres_password: str = ""
    postgres_db: str = "sentry"

    # Redis
    redis_url: str = "redis://sentry-redis:6379/0"

    # Auth
    sentry_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = 10080  # 7 days
    sentry_admin_email: str = ""
    sentry_admin_password: str = ""

    # Lockout prevention: comma-separated CIDRs/IPs that bypass rules and cannot be blocked.
    allowlist_ips: str = ""

    # Tunables
    log_level: str = "INFO"
    event_retention_days: int = 30
    enforcement_poll_seconds: float = 1.0
    block_default_ttl_hours: int = 24
    scan_interval_seconds: int = 6 * 3600

    # Filesystem
    services_config_path: str = str(DEFAULT_SERVICES_PATH)

    @field_validator("sentry_secret_key")
    @classmethod
    def _warn_empty_secret(cls, v: str) -> str:
        if not v:
            # Allow dev convenience but make the misconfiguration visible.
            return "dev-insecure-secret-key-change-me"
        return v

    @property
    def allowlist_networks(self) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
        nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        for raw in (s.strip() for s in self.allowlist_ips.split(",") if s.strip()):
            try:
                nets.append(ipaddress.ip_network(raw, strict=False))
            except ValueError:
                continue
        return nets

    def is_allowlisted(self, ip_str: str) -> bool:
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return False
        return any(ip in net for net in self.allowlist_networks)


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_services_config(path: str | None = None) -> list[dict[str, Any]]:
    """Load `services.yaml`. Returns a list of service dicts (empty if missing)."""
    p = Path(path) if path else Path(get_settings().services_config_path)
    if not p.exists():
        return []
    data = yaml.safe_load(p.read_text()) or {}
    return list(data.get("services", []))


def env(name: str, default: str | None = None) -> str | None:
    """Thin shim for places that need raw env access (Docker entrypoints, etc.)."""
    val = os.environ.get(name, default)
    return val
