"""FastAPI application factory + ASGI entrypoint.

CORS is open in v1 (homelab, internal network). All routers are mounted under
`/api`. WebSocket endpoints are `/ws/feed` and `/ws/alerts`.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api import (
    aggregate_router,
    alerts_router,
    audit_router,
    auth_router,
    blocks_router,
    events_router,
    health_router,
    rules_router,
    scans_router,
    services_router,
    signals_router,
)
from backend.bootstrap import run_first_run_bootstrap
from backend.logging import configure_logging, get_logger
from backend.redis_client import close_redis, ensure_consumer_groups, get_redis
from backend.ws.feed import FeedHub


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    log = get_logger("app")
    log.info("startup_begin")
    try:
        await ensure_consumer_groups()
    except Exception as e:
        log.warning("consumer_groups_failed", error=str(e))
    try:
        await run_first_run_bootstrap()
    except Exception as e:
        log.warning("bootstrap_failed", error=str(e))
    log.info("startup_complete")
    try:
        yield
    finally:
        await close_redis()
        log.info("shutdown_complete")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Homelab Sentry",
        description="Security monitor and traffic-control plane for homelabs",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # REST routers
    for r in (
        health_router,
        auth_router,
        services_router,
        events_router,
        signals_router,
        blocks_router,
        alerts_router,
        rules_router,
        scans_router,
        audit_router,
        aggregate_router,
    ):
        app.include_router(r, prefix="/api")

    feed_hub = FeedHub()

    @app.websocket("/ws/feed")
    async def ws_feed(ws: WebSocket) -> None:
        await feed_hub.connect(ws, channel="feed")

    @app.websocket("/ws/alerts")
    async def ws_alerts(ws: WebSocket) -> None:
        await feed_hub.connect(ws, channel="alerts")

    app.state.feed_hub = feed_hub

    return app


api = create_app()


def main() -> None:
    """Entry point for `sentry-api`. Runs uvicorn."""
    import uvicorn

    uvicorn.run("backend.app:api", host="0.0.0.0", port=8000, log_level="info", reload=False)
