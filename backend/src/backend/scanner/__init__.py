"""Vulnerability scanner.

Periodic + manual scans of configured hosts for common exposures.

See docs/scanner.md (to be written). Components:
- `checks/` — individual checks (http_probe, port_scan, tls).
- `engine.py` — orchestrates a single run.
- `scheduler.py` — periodic loop + manual-trigger listener.
- `types.py` — Finding dataclass.
"""

from backend.scanner.engine import derive_default_targets, execute_scan_run
from backend.scanner.scheduler import run_scan_scheduler, trigger_scan
from backend.scanner.types import Finding

__all__ = [
    "Finding",
    "derive_default_targets",
    "execute_scan_run",
    "run_scan_scheduler",
    "trigger_scan",
]
