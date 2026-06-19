"""`cve-probe-path` — flag requests for paths that exist only because of a known
exploit or scanner template.

Per docs/detection-rules.md. Path-prefix match, case-sensitive, trailing-slash
tolerant. Severity high + auto-block by default.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.rules.engine import EventPayload, RuleBase, SignalPayload

# Curated default path list from docs/detection-rules.md.
DEFAULT_PATHS: list[str] = [
    "/.env", "/.env.local", "/.env.production", "/.git/config",
    "/.git/HEAD", "/.DS_Store", "/.vscode/sftp.json", "/.aws/credentials",
    "/wp-admin/", "/wp-login.php", "/xmlrpc.php", "/wp-includes/",
    "/admin", "/administrator", "/phpmyadmin", "/phpinfo.php",
    "/info.php", "/console/", "/debug/default/view", "/actuator",
    "/actuator/env", "/actuator/health", "/server-status", "/server-info",
    "/telescope/requests", "/trace.axd", "/elmah.axd", "/v2/_catalog",
    "/api/v1/secrets", "/ecp/Current/exporttool", "/login.action", "/solr/admin",
    "/manager/html", "/jmx-console", "/jenkins/script", "/struts/webconsole",
    "/CGI-bin", "/cgi-sys", "/shell", "/backdoor",
    "/___proxy_subdomain_whm", "/___proxy_subdomain_cpanel", "/cpanel", "/whm",
    "/druid/index.html", "/api/graphql", "/graphql", "/graphql/api",
]


class CveProbePathRule(RuleBase):
    slug = "cve-probe-path"

    async def evaluate(
        self, event: EventPayload, session: AsyncSession
    ) -> list[SignalPayload]:
        paths: list[str] = self.params.get("paths", DEFAULT_PATHS)
        path = event.path
        # Trailing-slash-tolerant prefix match.
        normalized = path if path.endswith("/") else path + "/"
        matched = next((p for p in paths if normalized.startswith(p) or path.startswith(p)), None)
        if matched is None:
            return []
        return [
            SignalPayload(
                rule_id="",  # set by engine
                service_id=event.service_id,
                client_ip=event.client_ip,
                http_event_id=event.http_event_id,
                severity=self.severity,
                message=f"Probed known exploit path {matched}",
                evidence={"matched_path": path, "matched_pattern": matched},
                auto_block=self.auto_block,
                alert=self.alert,
                ttl_hours=self.ttl_hours,
                alert_key=f"cve-probe-path:{event.client_ip}:{event.service_id}",
            )
        ]
