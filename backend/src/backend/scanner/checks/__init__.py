"""Scanner checks registry."""

from backend.scanner.checks.http_probe import DEFAULT_PROBE_PATHS, run_http_probe
from backend.scanner.checks.port_scan import DEFAULT_PORTS, run_port_scan
from backend.scanner.checks.tls_check import run_tls_check
from backend.scanner.types import Finding

CHECKS = {
    "http_probe": run_http_probe,
    "port_scan": run_port_scan,
    "tls": run_tls_check,
}

ALL_CHECKS = list(CHECKS.keys())

__all__ = [
    "ALL_CHECKS",
    "CHECKS",
    "DEFAULT_PORTS",
    "DEFAULT_PROBE_PATHS",
    "Finding",
    "run_http_probe",
    "run_port_scan",
    "run_tls_check",
]
