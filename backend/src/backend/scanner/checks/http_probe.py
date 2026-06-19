"""HTTP probe check.

Hits a target with a curated list of common exploit / scanner paths and flags
non-404 responses. This is the *defensive* counterpart of the
`cve-probe-path` rule: that rule watches for incoming attacker requests; this
check finds paths your own service is unexpectedly answering.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import httpx

from backend.rules.cve_probe_path import DEFAULT_PATHS
from backend.scanner.types import Check, Finding

if TYPE_CHECKING:
    pass

# Default probe paths are the CVE list; that's the most common exposure.
DEFAULT_PROBE_PATHS: list[str] = DEFAULT_PATHS

# Status codes that suggest the path actually exists / is reachable.
SUSPECT_STATUSES = {200, 301, 302, 401, 403, 405, 500}


async def run_http_probe(
    target: str,
    paths: list[str] | None = None,
    timeout: float = 5.0,
) -> list[Finding]:
    """Probe `target` (a hostname or origin URL) for known exploit paths."""
    base = target
    if not base.startswith(("http://", "https://")):
        base = f"https://{base}"
    paths = paths or DEFAULT_PROBE_PATHS
    findings: list[Finding] = []
    # Cap to first 40 to keep runs bounded for v1.
    sample = paths[:40]

    async with httpx.AsyncClient(
        timeout=timeout, follow_redirects=False, verify=False
    ) as client:
        for path in sample:
            url = path if path.startswith(("http://", "https://")) else f"{base}{path}"
            try:
                resp = await client.get(url)
            except (httpx.RequestError, httpx.HTTPError):
                # Treat unreachable targets as info-level findings (host-level,
                # not per-path) — emit once per target via caller, not here.
                continue
            status = resp.status_code
            if status in SUSPECT_STATUSES:
                severity = _severity_for(path, status)
                findings.append(
                    Finding(
                        target=target,
                        check="http_probe",
                        severity=severity,
                        title=f"{status} on {path}",
                        detail=(
                            f"GET {url} → {status} {resp.reason_phrase}. "
                            f"This path returned a non-404 response, suggesting it "
                            f"is handled by the service."
                        ),
                        evidence={
                            "path": path,
                            "status": status,
                            "content_length": len(resp.content),
                            "server": resp.headers.get("server", ""),
                        },
                    )
                )
    return findings


def _severity_for(path: str, status: int) -> str:
    """Heuristic: secrets-ish paths + 200/401 = high; admin + 200 = medium;
    everything else = low/info."""
    high_paths = ("/.env", "/.git", "/.aws", "/api/v1/secrets")
    medium_paths = ("/admin", "/wp-admin", "/phpmyadmin", "/console/", "/actuator/env")
    if any(p in path for p in high_paths):
        return "high" if status in (200, 401, 403) else "medium"
    if any(p in path for p in medium_paths):
        return "medium" if status == 200 else "low"
    return "low" if status == 200 else "info"


__all__: list[str] = ["run_http_probe", "DEFAULT_PROBE_PATHS"]
