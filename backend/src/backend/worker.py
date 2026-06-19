"""Unified worker entrypoint.

In v1 we run all loops in one process: ingest (one task per service), rule
engine, action dispatcher, enforcement, retention. They share the same asyncio
loop + DB engine.

Set `SENTRY_WORKER_LOOPS` to filter (comma-separated: ingest,rule_engine,
dispatcher,enforcement,retention).
"""

from __future__ import annotations

import asyncio
import os

from backend.db import dispose_engine
from backend.ingest import run_ingest_workers
from backend.logging import configure_logging, get_logger
from backend.loops import (
    run_action_dispatcher,
    run_enforcement_worker,
    run_retention_loop,
    run_rule_engine,
)
from backend.redis_client import close_redis, ensure_consumer_groups
from backend.scanner import run_scan_scheduler


async def amain() -> None:
    configure_logging()
    log = get_logger("worker")
    await ensure_consumer_groups()

    selected = set(
        s.strip()
        for s in os.environ.get(
            "SENTRY_WORKER_LOOPS", "ingest,rule_engine,dispatcher,enforcement,retention"
        ).split(",")
        if s.strip()
    )

    stop = asyncio.Event()
    tasks: list[asyncio.Task] = []

    if "rule_engine" in selected:
        tasks.append(asyncio.create_task(run_rule_engine(stop), name="rule_engine"))
    if "dispatcher" in selected:
        tasks.append(asyncio.create_task(run_action_dispatcher(stop), name="dispatcher"))
    if "enforcement" in selected:
        tasks.append(asyncio.create_task(run_enforcement_worker(stop), name="enforcement"))
    if "retention" in selected:
        tasks.append(asyncio.create_task(run_retention_loop(stop), name="retention"))
    if "ingest" in selected:
        ingest_task = await run_ingest_workers()
        if ingest_task is not None:
            tasks.append(ingest_task)

    log.info("worker_started", loops=[t.get_name() for t in tasks])

    # Wait for Ctrl-C / SIGTERM.
    try:
        await stop.wait()
    except asyncio.CancelledError:
        pass
    finally:
        stop.set()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await close_redis()
        await dispose_engine()
        log.info("worker_stopped")


def _install_signal_handlers(stop: asyncio.Event) -> None:
    import signal

    def _handler(*_: object) -> None:
        stop.set()

    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _handler)
        except NotImplementedError:
            signal.signal(sig, lambda *_: stop.set())


def main() -> None:
    asyncio.run(_main_with_signals())


async def _main_with_signals() -> None:
    stop = asyncio.Event()
    _install_signal_handlers(stop)

    # Run amain but allow the signal handlers to set the stop event by wrapping
    # it so amain returns once `stop` is set.
    configure_logging()
    log = get_logger("worker")
    await ensure_consumer_groups()

    selected = set(
        s.strip()
        for s in os.environ.get(
            "SENTRY_WORKER_LOOPS", "ingest,rule_engine,dispatcher,enforcement,retention,scanner"
        ).split(",")
        if s.strip()
    )

    tasks: list[asyncio.Task] = []
    if "rule_engine" in selected:
        tasks.append(asyncio.create_task(run_rule_engine(stop), name="rule_engine"))
    if "dispatcher" in selected:
        tasks.append(asyncio.create_task(run_action_dispatcher(stop), name="dispatcher"))
    if "enforcement" in selected:
        tasks.append(asyncio.create_task(run_enforcement_worker(stop), name="enforcement"))
    if "retention" in selected:
        tasks.append(asyncio.create_task(run_retention_loop(stop), name="retention"))
    if "scanner" in selected:
        tasks.append(asyncio.create_task(run_scan_scheduler(stop), name="scanner"))
    if "ingest" in selected:
        ingest_task = await run_ingest_workers()
        if ingest_task is not None:
            tasks.append(ingest_task)

    log.info("worker_started", loops=[t.get_name() for t in tasks])
    try:
        await stop.wait()
    finally:
        stop.set()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await close_redis()
        await dispose_engine()
        log.info("worker_stopped")
