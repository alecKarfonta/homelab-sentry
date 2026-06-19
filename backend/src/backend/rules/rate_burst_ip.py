"""`rate-burst-ip` — one IP making requests at a rate no human could.

Stateful: sliding-window counters in `rule_state`, keyed by `ip:<addr>`. Uses a
bounded list of recent timestamps + a distinct-path set.

Match: BOTH request_threshold AND distinct_paths_threshold in the window.
This separates a legit poller (high count, low path diversity) from a crawler.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from backend.rules.engine import EventPayload, RuleBase, SignalPayload

DEFAULT_WINDOW_SECONDS = 60
DEFAULT_REQUEST_THRESHOLD = 60
DEFAULT_DISTINCT_PATHS_THRESHOLD = 20


class RateBurstIpRule(RuleBase):
    slug = "rate-burst-ip"

    async def evaluate(
        self, event: EventPayload, session: AsyncSession
    ) -> list[SignalPayload]:
        window_s: int = int(self.params.get("window_seconds", DEFAULT_WINDOW_SECONDS))
        req_thresh: int = int(self.params.get("request_threshold", DEFAULT_REQUEST_THRESHOLD))
        path_thresh: int = int(
            self.params.get("distinct_paths_threshold", DEFAULT_DISTINCT_PATHS_THRESHOLD)
        )

        cutoff = event.ts - timedelta(seconds=window_s)
        key = f"ip:{event.client_ip}"
        state = await self.get_state(session, key)

        timestamps: deque = deque(state.get("timestamps", []), maxlen=2000)
        paths: list[str] = list(state.get("paths", []))
        path_set: set[str] = set(state.get("path_set", []))

        timestamps.append(event.ts.isoformat())
        paths.append(event.path_normalized)
        path_set.add(event.path_normalized)

        # Trim by cutoff.
        keep_idx = 0
        for i, ts_iso in enumerate(timestamps):
            if datetime.fromisoformat(ts_iso) >= cutoff:
                keep_idx = i
                break
        else:
            keep_idx = len(timestamps)

        # Convert deque to list for slicing.
        ts_list = list(timestamps)
        recent_ts = ts_list[keep_idx:]
        recent_paths = paths[keep_idx:]
        recent_paths_set = set(recent_paths)

        new_state = {
            "timestamps": list(recent_ts),
            "path_set": list(recent_paths_set),
            "paths": recent_paths,
            "last_event_ts": event.ts.isoformat(),
        }
        await self.set_state(session, key, new_state)

        request_count = len(recent_ts)
        distinct_paths = len(recent_paths_set)
        if request_count < req_thresh or distinct_paths < path_thresh:
            return []

        top_paths = sorted(recent_paths_set)[:10]
        return [
            SignalPayload(
                rule_id="",
                service_id=event.service_id,
                client_ip=event.client_ip,
                http_event_id=event.http_event_id,
                severity=self.severity,
                message=(
                    f"Rate burst: {request_count} requests, {distinct_paths} distinct "
                    f"paths in {window_s}s"
                ),
                evidence={
                    "window_seconds": window_s,
                    "request_count": request_count,
                    "distinct_paths": distinct_paths,
                    "top_paths": top_paths,
                },
                auto_block=self.auto_block,
                alert=self.alert,
                ttl_hours=self.ttl_hours,
                alert_key=f"rate-burst-ip:{event.client_ip}:{event.service_id}",
            )
        ]
