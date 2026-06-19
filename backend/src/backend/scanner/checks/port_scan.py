"""Port scan check.

Connects to a list of common ports on a target host. Treats anything that
accepts a TCP connection as a finding (info-level for well-known web ports,
medium-level for admin / database / Redis-style ports that should not be
exposed publicly).
"""

from __future__ import annotations

import asyncio
import socket

from backend.scanner.types import Finding

# Default ports to probe. Categorized for severity assignment.
WEB_PORTS = {80, 443, 8080, 8443}
ADMIN_DB_PORTS = {
    22,    # ssh
    23,    # telnet
    25,    # smtp
    3306,  # mysql
    5432,  # postgres
    6379,  # redis
    27017, # mongo
    9200,  # elasticsearch
    11211, # memcached
    9000,  # php-fpm / various admin
    2222,  # alt ssh
    21,    # ftp
}

DEFAULT_PORTS: list[int] = sorted(WEB_PORTS | ADMIN_DB_PORTS | {25, 53, 110, 143, 993, 995})

CONNECT_TIMEOUT = 2.0


async def _port_open(host: str, port: int) -> bool:
    try:
        fut = asyncio.open_connection(host, port)
        reader, writer = await asyncio.wait_for(fut, timeout=CONNECT_TIMEOUT)
    except (asyncio.TimeoutError, OSError, ConnectionRefusedError):
        return False
    except Exception:
        return False
    try:
        writer.close()
        await writer.wait_closed()
    except Exception:
        pass
    return True


async def run_port_scan(
    host: str,
    ports: list[int] | None = None,
) -> list[Finding]:
    """Probe `host` (hostname, no scheme) for the given ports."""
    ports = ports or DEFAULT_PORTS
    # Cap concurrency.
    sem = asyncio.Semaphore(16)

    async def check(port: int) -> Finding | None:
        async with sem:
            if not await _port_open(host, port):
                return None
            if port in ADMIN_DB_PORTS:
                severity = "high"
                title = f"port {port}/tcp open — admin/db service publicly reachable"
            elif port in WEB_PORTS:
                severity = "info"
                title = f"port {port}/tcp open — web service"
            else:
                severity = "low"
                title = f"port {port}/tcp open"
            return Finding(
                target=host,
                check="port_scan",
                severity=severity,  # type: ignore[arg-type]
                title=title,
                detail=_port_detail(port),
                evidence={"host": host, "port": port, "protocol": "tcp"},
            )

    results = await asyncio.gather(*(check(p) for p in ports))
    return [f for f in results if f is not None]


def _port_detail(port: int) -> str:
    known = {
        22: "SSH. Should not be exposed to the open internet; restrict to Tailscale/VPN.",
        23: "Telnet. Insecure — should not be running, let alone public.",
        21: "FTP. Plaintext credentials; do not expose.",
        25: "SMTP. Common abuse target if open relay misconfigured.",
        3306: "MySQL. Database ports should never be internet-reachable.",
        5432: "PostgreSQL. Database ports should never be internet-reachable.",
        6379: "Redis. Frequently abused for cryptominers when unauthenticated.",
        27017: "MongoDB. Frequently abused when unauthenticated.",
        9200: "Elasticsearch. Frequently abused when unauthenticated.",
        11211: "Memcached. Used in UDP-amplification DDoS when exposed.",
        9000: "Various admin interfaces (PHP-FPM, Portainer, etc.).",
        2222: "Alternate SSH; check intended exposure.",
    }
    return known.get(port, "Open port detected.")


__all__ = ["run_port_scan", "DEFAULT_PORTS"]
