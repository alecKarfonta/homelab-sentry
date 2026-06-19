"""TLS check.

Verifies the certificate chain on a target's HTTPS port. Flags:
- expired certs (high)
- soon-to-expire (medium if <14d, low if <30d)
- self-signed / unverifiable (medium)
"""

from __future__ import annotations

import socket
import ssl
from datetime import datetime, timedelta, timezone

from backend.scanner.types import Finding

CONNECT_TIMEOUT = 5.0


async def run_tls_check(host: str) -> list[Finding]:
    """Connect to `host:443` and inspect the certificate."""
    findings: list[Finding] = []
    ctx = ssl.create_default_context()
    # We want to retrieve the cert even when verification fails.
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    try:
        loop_socket = socket.create_connection((host, 443), timeout=CONNECT_TIMEOUT)
    except (socket.timeout, OSError, ConnectionRefusedError):
        return [
            Finding(
                target=host,
                check="tls",
                severity="info",
                title=":443 unreachable",
                detail=f"Could not open TCP connection to {host}:443.",
                evidence={"host": host, "port": 443},
            )
        ]

    try:
        with ctx.wrap_socket(loop_socket, server_hostname=host) as ssock:
            cert_der = ssock.getpeercert(binary_form=True)
            verified = False
            try:
                ctx2 = ssl.create_default_context()
                with socket.create_connection((host, 443), timeout=CONNECT_TIMEOUT) as s2:
                    with ctx2.wrap_socket(s2, server_hostname=host):
                        verified = True
            except (ssl.SSLError, OSError):
                verified = False

        # Parse cert dates — use the default-context getpeercert for the dict.
        not_after: datetime | None = None
        not_before: datetime | None = None
        try:
            ctx3 = ssl.create_default_context()
            ctx3.check_hostname = False
            ctx3.verify_mode = ssl.CERT_NONE
            with socket.create_connection((host, 443), timeout=CONNECT_TIMEOUT) as s3:
                with ctx3.wrap_socket(s3, server_hostname=host) as s4:
                    cert_dict = s4.getpeercert()
            if cert_dict:
                not_after = _parse_ssltime(cert_dict.get("notAfter"))
                not_before = _parse_ssltime(cert_dict.get("notBefore"))
        except Exception:
            pass

        if not verified:
            findings.append(
                Finding(
                    target=host,
                    check="tls",
                    severity="medium",
                    title="TLS certificate not verifiable",
                    detail=(
                        "The cert chain did not validate against system roots. This usually "
                        "means self-signed, expired, or misconfigured intermediate certs."
                    ),
                    evidence={"host": host, "verified": False},
                )
            )

        if not_after is not None:
            now = datetime.now(timezone.utc)
            if not_after < now:
                findings.append(
                    Finding(
                        target=host,
                        check="tls",
                        severity="high",
                        title=f"TLS certificate expired",
                        detail=f"Cert expired on {not_after.isoformat()}.",
                        evidence={"host": host, "not_after": not_after.isoformat()},
                    )
                )
            else:
                remaining = not_after - now
                if remaining < timedelta(days=14):
                    findings.append(
                        Finding(
                            target=host,
                            check="tls",
                            severity="medium",
                            title=f"TLS cert expires in {remaining.days}d",
                            detail=f"Cert expires on {not_after.isoformat()}.",
                            evidence={"host": host, "not_after": not_after.isoformat()},
                        )
                    )
                elif remaining < timedelta(days=30):
                    findings.append(
                        Finding(
                            target=host,
                            check="tls",
                            severity="low",
                            title=f"TLS cert expires in {remaining.days}d",
                            detail=f"Cert expires on {not_after.isoformat()}.",
                            evidence={"host": host, "not_after": not_after.isoformat()},
                        )
                    )

        if not_before is not None and not_before > datetime.now(timezone.utc):
            findings.append(
                Finding(
                    target=host,
                    check="tls",
                    severity="medium",
                    title="TLS cert not yet valid",
                    detail=f"Cert notBefore is in the future: {not_before.isoformat()}.",
                    evidence={"host": host, "not_before": not_before.isoformat()},
                )
            )

        # Silence the unused-variable warning by referencing cert_der once.
        _ = cert_der
    except ssl.SSLError as e:
        findings.append(
            Finding(
                target=host,
                check="tls",
                severity="medium",
                title="TLS handshake failed",
                detail=f"SSL error: {e}",
                evidence={"host": host},
            )
        )
    finally:
        try:
            loop_socket.close()
        except Exception:
            pass

    if not findings:
        findings.append(
            Finding(
                target=host,
                check="tls",
                severity="info",
                title="TLS handshake OK",
                detail="Cert chain verified, no expiry concerns in the next 14 days.",
                evidence={"host": host, "verified": True},
            )
        )

    return findings


def _parse_ssltime(s: str | None) -> datetime | None:
    """Parse the format OpenSSL returns in `notAfter`/`notBefore`."""
    if not s:
        return None
    for fmt in (
        "%b %d %H:%M:%S %Y %Z",  # 'Sep  7 12:00:00 2024 GMT'
        "%b %d %H:%M:%S %Y GMT",
    ):
        try:
            d = datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            return d
        except ValueError:
            continue
    return None


__all__ = ["run_tls_check"]
