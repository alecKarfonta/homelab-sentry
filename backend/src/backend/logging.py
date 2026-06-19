"""Structured logging setup.

Uses structlog with a JSON renderer in production and a human-readable
console renderer otherwise. The "git/system" theme: terse, key=value,
deterministic ordering.
"""

from __future__ import annotations

import logging
import sys

import structlog

from backend.config import get_settings


def configure_logging() -> None:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level,
    )

    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    # Dev: readable key=value renderer. Prod: JSON for shippers.
    render_json = settings.log_level.upper() != "DEBUG"
    structlog.configure(
        processors=shared_processors
        + [
            structlog.processors.JSONRenderer()
            if render_json
            else structlog.dev.ConsoleRenderer(colors=False),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
