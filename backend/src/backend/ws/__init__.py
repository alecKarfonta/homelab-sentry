"""WebSocket feed hub.

Maintains a set of connected clients per channel (`feed`, `alerts`). The ingest /
dispatcher loops call `broadcast()` to push new events, signals, and alerts to
every connected browser.

Backpressure (per docs/ui-design.md): if a client's send queue exceeds a
threshold, low-severity events are dropped.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from backend.logging import get_logger

MAX_PER_CLIENT_QUEUE = 1000


class FeedHub:
    def __init__(self) -> None:
        self._clients: dict[WebSocket, asyncio.Queue[dict[str, Any]]] = {}
        self._lock = asyncio.Lock()
        self._log = get_logger("ws.feed")

    async def connect(self, ws: WebSocket, channel: str) -> None:
        await ws.accept()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=MAX_PER_CLIENT_QUEUE)
        async with self._lock:
            self._clients[ws] = queue
        self._log.info("ws_connect", channel=channel, clients=len(self._clients))
        try:
            while True:
                payload = await queue.get()
                await ws.send_text(json.dumps(payload, default=str))
        except WebSocketDisconnect:
            pass
        except Exception as e:
            self._log.warning("ws_error", error=str(e))
        finally:
            async with self._lock:
                self._clients.pop(ws, None)
            self._log.info("ws_disconnect", clients=len(self._clients))

    async def broadcast(self, payload: dict[str, Any]) -> None:
        """Send to all connected clients. Drop oldest low-severity messages if full."""
        async with self._lock:
            clients = list(self._clients.items())
        for ws, queue in clients:
            try:
                if queue.full():
                    severity = payload.get("severity")
                    # Drop low-priority items to relieve backpressure.
                    if severity in ("info", "low", None):
                        continue
                    # Critical/high-priority: drop one queued low-severity item to make room.
                    try:
                        queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                queue.put_nowait(payload)
            except Exception as e:
                self._log.warning("broadcast_failed", error=str(e))


_hub_singleton: FeedHub | None = None


def get_global_hub() -> FeedHub:
    """Used by background workers (running in the same process as the API).

    In v1 we run the API + worker in the same process for simplicity; the hub is
    a process-local singleton. v2 can swap in a Redis pub/sub fan-out.
    """
    global _hub_singleton
    if _hub_singleton is None:
        _hub_singleton = FeedHub()
    return _hub_singleton
