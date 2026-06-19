"""Ingest worker.

For each configured service, starts a FileTailer on its access log, parses each
line, publishes a normalized event payload onto the `events` Redis stream.

In v1 we run one task per service inside the unified worker process.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from backend.config import get_settings, load_services_config
from backend.db import session_scope
from backend.ingest.parsers import normalize_path, parse_line
from backend.ingest.tailer import FileTailer
from backend.logging import get_logger
from backend.models import Service
from backend.redis_client import STREAM_EVENTS, encode_stream_payload, get_redis
from sqlalchemy import select

# Where position files live inside the container.
DEFAULT_STATE_DIR = Path("/var/lib/sentry/ingest")


def categorize_user_agent(ua: str) -> str:
    ua_l = (ua or "").lower()
    if not ua_l:
        return "unknown"
    if any(t in ua_l for t in ("l9scan", "leakix", "masscan", "nikto", "sqlmap", "nuclei", "zgrab")):
        return "scanner"
    if "claudebot" in ua_l:
        return "crawler_claude"
    if "gptbot" in ua_l:
        return "crawler_openai"
    if "googlebot" in ua_l:
        return "crawler_google"
    if "bingbot" in ua_l:
        return "crawler_bing"
    if "curl" in ua_l or "wget" in ua_l:
        return "library"
    if "mozilla" in ua_l or "chrome" in ua_l or "safari" in ua_l:
        return "browser"
    return "unknown"


async def _load_service_map() -> dict[str, dict[str, Any]]:
    """Map service name → row dict (id, allow_paths, route_prefixes, is_active).

    `route_prefixes` comes from `log_source_config.route_prefixes` — used when
    multiple services share a single edge log and must be attributed by path.
    """
    async with session_scope() as session:
        result = await session.execute(select(Service))
        rows = result.scalars().all()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        lsc = r.log_source_config or {}
        prefixes = [p for p in (lsc.get("route_prefixes") or []) if isinstance(p, str)]
        out[r.name] = {
            "id": str(r.id),
            "allow_paths": set(r.allow_paths or []),
            "route_prefixes": prefixes,
            "is_active": r.is_active,
        }
    return out


def _match_service_by_prefix(
    path: str, services: dict[str, dict[str, Any]], fallback: str | None
) -> str | None:
    """Pick the service whose route_prefixes match this request path.

    Longest-prefix-wins. Falls back to `fallback` (typically a catch-all edge
    service) when no prefix matches. Returns None if nothing applies.
    """
    best_name: str | None = None
    best_len = -1
    for name, svc in services.items():
        for prefix in svc.get("route_prefixes", []):
            if path == prefix or path.startswith(prefix.rstrip("/") + "/") or path.startswith(prefix):
                if len(prefix) > best_len:
                    best_name = name
                    best_len = len(prefix)
    return best_name or fallback


async def _ingest_one(spec: dict[str, Any], state_dir: Path) -> None:
    """Single-service ingest (legacy v1 path): one tailer, one service."""
    await _ingest_shared_log([spec], state_dir, fallback_service=spec["name"])


async def _ingest_shared_log(
    specs: list[dict[str, Any]],
    state_dir: Path,
    fallback_service: str | None,
) -> None:
    """Tail one log file and attribute each line to one of `specs` by prefix.

    All `specs` must share the same `log_source.path`. Used both for the
    single-service case (one spec, no prefix matching, fallback=name) and the
    edge-proxy case (many specs sharing one access log, plus a catch-all).
    """
    log = get_logger("ingest.worker")
    first = specs[0]
    name = first["name"]
    src = first.get("log_source", {}) or {}
    path = src.get("path")
    fmt = src.get("format", "combined")
    if not path:
        log.warning("ingest_skip_no_path", service=name)
        return

    service_map = await _load_service_map()
    # Only keep services that are (a) in our spec list and (b) active.
    spec_names = {s["name"] for s in specs}
    active_map = {
        n: m for n, m in service_map.items() if n in spec_names and m.get("is_active")
    }
    if not active_map:
        log.warning("ingest_skip_inactive_or_unknown", services=sorted(spec_names))
        return
    if fallback_service is not None and fallback_service not in active_map:
        log.warning("ingest_fallback_not_active", fallback=fallback_service)
        fallback_service = None

    tailer = FileTailer(path, state_dir)
    redis = get_redis()
    log.info(
        "ingest_started",
        services=sorted(active_map.keys()),
        path=path,
        format=fmt,
        fallback=fallback_service,
    )

    async for line in tailer.tail():
        if not line:
            continue
        parsed = parse_line(line, fmt=fmt)
        if parsed is None:
            continue
        svc_name = _match_service_by_prefix(parsed["path"], active_map, fallback_service)
        if svc_name is None:
            continue
        svc = active_map[svc_name]
        path_norm = normalize_path(parsed["path"])
        payload = {
            "service_id": svc["id"],
            "client_ip": parsed["client_ip"],
            "method": parsed["method"],
            "path": parsed["path"],
            "path_normalized": path_norm,
            "status": parsed["status"],
            "bytes_sent": parsed["bytes_sent"],
            "user_agent": parsed["user_agent"],
            "user_agent_category": categorize_user_agent(parsed["user_agent"]),
            "referer": parsed["referer"],
            "ts": parsed["ts"].isoformat(),
            "extra": {},
        }
        try:
            await redis.xadd(STREAM_EVENTS, encode_stream_payload(payload))
        except Exception as e:  # pragma: no cover
            log.error("ingest_xadd_failed", error=str(e))
            await asyncio.sleep(1)


async def run_ingest_workers(state_dir: Path | None = None) -> asyncio.Task[None]:
    """Spawn ingest tasks. Returns a single aggregate task.

    Services that share the same `log_source.path` are coalesced into one
    tailer (shared-log mode) so an edge proxy with many upstreams doesn't
    result in N redundant reads of the same file. Each line is attributed to
    the matching service by `route_prefixes`, falling back to the service
    marked `is_fallback: true` (typically named `*-edge` or `edge`).
    """
    state_dir = state_dir or DEFAULT_STATE_DIR
    state_dir.mkdir(parents=True, exist_ok=True)
    specs = load_services_config()
    if not specs:
        get_logger("ingest.worker").warning("ingest_no_services_configured")

    # Group specs by their log path.
    by_path: dict[str, list[dict[str, Any]]] = {}
    for spec in specs:
        src = spec.get("log_source", {}) or {}
        p = src.get("path")
        if not p:
            get_logger("ingest.worker").warning(
                "ingest_skip_no_path", service=spec.get("name")
            )
            continue
        by_path.setdefault(p, []).append(spec)

    tasks: list[asyncio.Task[None]] = []
    for _path, group in by_path.items():
        if len(group) == 1:
            tasks.append(asyncio.create_task(_ingest_one(group[0], state_dir)))
        else:
            # Shared log: pick the fallback (explicit is_fallback, else the one
            # with no route_prefixes, else None).
            fallback = next((s["name"] for s in group if s.get("is_fallback")), None)
            if fallback is None:
                fallback = next(
                    (s["name"] for s in group if not (s.get("log_source", {}) or {}).get("route_prefixes")),
                    None,
                )
            tasks.append(
                asyncio.create_task(_ingest_shared_log(group, state_dir, fallback))
            )

    async def _all() -> None:
        if not tasks:
            return
        await asyncio.gather(*tasks, return_exceptions=True)

    return asyncio.create_task(_all())
