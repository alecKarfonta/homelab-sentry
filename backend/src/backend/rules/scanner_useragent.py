"""`scanner-useragent` — flag requests identifying themselves as scanners /
attack tools in the UA string. Case-insensitive substring match.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from backend.rules.engine import EventPayload, RuleBase, SignalPayload

DEFAULT_SUBSTRINGS: list[str] = [
    "l9scan", "leakix", "masscan", "nmap", "nikto", "sqlmap",
    "dirbuster", "gobuster", "wpscan", "nuclei", "zgrab", "crawler-ns",
    "acunetix", "nessus", "openvas", "hydra", "metasploit", "curl/7",
]


class ScannerUserAgentRule(RuleBase):
    slug = "scanner-useragent"

    async def evaluate(
        self, event: EventPayload, session: AsyncSession
    ) -> list[SignalPayload]:
        substrings: list[str] = self.params.get("user_agent_substrings", DEFAULT_SUBSTRINGS)
        ua = (event.user_agent or "").lower()
        matched = next((s for s in substrings if s.lower() in ua), None)
        if matched is None:
            return []
        return [
            SignalPayload(
                rule_id="",
                service_id=event.service_id,
                client_ip=event.client_ip,
                http_event_id=event.http_event_id,
                severity=self.severity,
                message=f"Scanner user-agent: {matched}",
                evidence={"matched_substring": matched, "user_agent": event.user_agent},
                auto_block=self.auto_block,
                alert=self.alert,
                ttl_hours=self.ttl_hours,
                alert_key=f"scanner-useragent:{event.client_ip}:{event.service_id}",
            )
        ]
