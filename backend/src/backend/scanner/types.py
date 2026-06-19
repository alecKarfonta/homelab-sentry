"""A single finding from a scan check.

Mirrors the `scan_findings` table; used internally by the scanner engine before
rows are persisted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Severity = Literal["info", "low", "medium", "high", "critical"]
Check = Literal["http_probe", "port_scan", "tls"]


@dataclass
class Finding:
    target: str
    check: Check
    severity: Severity
    title: str
    detail: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)
