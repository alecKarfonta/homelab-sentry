"""Rule catalog.

`DEFAULT_RULES` is the seed metadata inserted into the `rules` table on first
run. `RULE_FACTORIES` maps slug → constructor that takes a rule row and returns
a rule instance.
"""

from __future__ import annotations

from typing import Any

from backend.models import Rule
from backend.rules.cve_probe_path import DEFAULT_PATHS, CveProbePathRule
from backend.rules.rate_burst_ip import (
    DEFAULT_DISTINCT_PATHS_THRESHOLD,
    DEFAULT_REQUEST_THRESHOLD,
    DEFAULT_WINDOW_SECONDS,
    RateBurstIpRule,
)
from backend.rules.scanner_useragent import DEFAULT_SUBSTRINGS, ScannerUserAgentRule


DEFAULT_RULES: list[dict[str, Any]] = [
    {
        "slug": "cve-probe-path",
        "name": "Known exploit / CVE path probe",
        "description": (
            "Flags requests for paths that exist only because of a known exploit or "
            "scanner template (/.env, /.git/config, /actuator/env, ...)."
        ),
        "category": "cve_probe",
        "default_severity": "high",
        "default_auto_block": True,
        "default_alert": True,
        "default_ttl_hours": 24,
        "params_schema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}},
            },
            "default": {"paths": DEFAULT_PATHS},
        },
        "params": {"paths": DEFAULT_PATHS},
    },
    {
        "slug": "scanner-useragent",
        "name": "Known scanner user-agent",
        "description": (
            "Flags requests whose User-Agent identifies a known scanner or attack tool "
            "(l9scan, masscan, nikto, sqlmap, ...). Case-insensitive substring match."
        ),
        "category": "scanner_ua",
        "default_severity": "high",
        "default_auto_block": True,
        "default_alert": True,
        "default_ttl_hours": 24 * 30,  # 30d per detection-rules.md
        "params_schema": {
            "type": "object",
            "properties": {
                "user_agent_substrings": {
                    "type": "array",
                    "items": {"type": "string"},
                }
            },
            "default": {"user_agent_substrings": DEFAULT_SUBSTRINGS},
        },
        "params": {"user_agent_substrings": DEFAULT_SUBSTRINGS},
    },
    {
        "slug": "rate-burst-ip",
        "name": "Per-IP rate + path-diversity burst",
        "description": (
            "Flags IPs making >= request_threshold requests AND >= distinct_paths_threshold "
            "distinct paths within window_seconds. Designed to not trip on a single legit "
            "poller."
        ),
        "category": "rate_burst",
        "default_severity": "medium",
        "default_auto_block": False,
        "default_alert": False,
        "default_ttl_hours": 24,
        "params_schema": {
            "type": "object",
            "properties": {
                "window_seconds": {"type": "integer", "minimum": 5, "default": DEFAULT_WINDOW_SECONDS},
                "request_threshold": {"type": "integer", "minimum": 1, "default": DEFAULT_REQUEST_THRESHOLD},
                "distinct_paths_threshold": {
                    "type": "integer",
                    "minimum": 1,
                    "default": DEFAULT_DISTINCT_PATHS_THRESHOLD,
                },
            },
            "default": {
                "window_seconds": DEFAULT_WINDOW_SECONDS,
                "request_threshold": DEFAULT_REQUEST_THRESHOLD,
                "distinct_paths_threshold": DEFAULT_DISTINCT_PATHS_THRESHOLD,
            },
        },
        "params": {
            "window_seconds": DEFAULT_WINDOW_SECONDS,
            "request_threshold": DEFAULT_REQUEST_THRESHOLD,
            "distinct_paths_threshold": DEFAULT_DISTINCT_PATHS_THRESHOLD,
        },
    },
]


RULE_FACTORIES = {
    "cve-probe-path": CveProbePathRule,
    "scanner-useragent": ScannerUserAgentRule,
    "rate-burst-ip": RateBurstIpRule,
}
