"""nginx access-log parsers.

Supports two formats:
- `combined` (default) — the standard `$remote_addr - $remote_user [$time_local]
  "$request" $status $body_bytes_sent "$http_referer" "$http_user_agent"` line.
- `json` — one JSON object per line. Recognizes common nginx-json field names
  (time_local/ts, remote_addr/client_ip, request, status, body_bytes_sent/bytes_sent,
  http_referer/referer, http_user_agent/user_agent, http_x_forwarded_for/xff).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote

# nginx combined regex.
#   192.168.1.1 - - [10/Oct/2023:12:00:00 +0000] "GET /path?x=1 HTTP/1.1" 200 1234
#   "https://ref.example/" "Mozilla/5.0..."
COMBINED_RE = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] '
    r'"(?P<request>[^"]*)" (?P<status>\d+) (?P<bytes>\d+) '
    r'"(?P<referer>[^"]*)" "(?P<ua>[^"]*)"'
)


def parse_combined(line: str) -> dict[str, Any] | None:
    m = COMBINED_RE.match(line)
    if not m:
        return None
    g = m.groupdict()
    request = g["request"]
    parts = request.split(" ")
    if len(parts) >= 3:
        method = parts[0]
        url = parts[1]
        # parts[2] is the HTTP version, which we don't need.
    elif len(parts) == 1:
        method, url = "GET", parts[0]
    else:
        method, url = "UNKNOWN", request

    raw_path = url.split("?", 1)[0]
    path = unquote(raw_path)
    try:
        status = int(g["status"])
    except (TypeError, ValueError):
        status = 0
    try:
        bytes_sent = int(g["bytes"])
    except (TypeError, ValueError):
        bytes_sent = 0
    try:
        ts = datetime.strptime(g["time"], "%d/%b/%Y:%H:%M:%S %z")
    except ValueError:
        ts = datetime.now(timezone.utc)
    referer = g.get("referer") or None
    if referer == "-" or not referer:
        referer = None
    ua = g.get("ua", "") or ""

    return {
        "client_ip": g["ip"],
        "method": method,
        "path": path,
        "status": status,
        "bytes_sent": bytes_sent,
        "user_agent": ua,
        "referer": referer,
        "ts": ts,
    }


def parse_json(line: str) -> dict[str, Any] | None:
    try:
        obj = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None

    def pick(*keys: str, default: Any = None) -> Any:
        for k in keys:
            if k in obj and obj[k] not in (None, "", "-"):
                return obj[k]
        return default

    request = pick("request", "http_request")
    parts = str(request).split(" ")
    if len(parts) >= 2:
        method = parts[0]
        url = parts[1]
    elif request:
        method, url = "GET", str(request)
    else:
        method = pick("method", "http_method", default="GET")
        url = pick("uri", "path", default="/")

    raw_path = str(url).split("?", 1)[0]
    path = unquote(raw_path)

    time_raw = pick("time_local", "time", "ts", "timestamp", "msec")
    try:
        ts = (
            datetime.fromisoformat(str(time_raw))
            if isinstance(time_raw, str)
            else datetime.fromtimestamp(float(time_raw), tz=timezone.utc)
        )
    except (ValueError, TypeError):
        ts = datetime.now(timezone.utc)

    return {
        "client_ip": str(pick("remote_addr", "client_ip", "src_ip", default="0.0.0.0")),
        "method": method,
        "path": path,
        "status": int(pick("status", "http_status", default=0) or 0),
        "bytes_sent": int(pick("body_bytes_sent", "bytes_sent", "bytes", default=0) or 0),
        "user_agent": str(pick("http_user_agent", "user_agent", default="") or ""),
        "referer": pick("http_referer", "referer") or None,
        "ts": ts,
    }


def parse_line(line: str, fmt: str = "combined") -> dict[str, Any] | None:
    line = line.rstrip("\n")
    if not line:
        return None
    if fmt == "json":
        return parse_json(line)
    return parse_combined(line)


def normalize_path(path: str) -> str:
    """Lowercased, trailing-slash stripped, query stripped."""
    p = path.split("?", 1)[0]
    p = unquote(p)
    if len(p) > 1 and p.endswith("/"):
        p = p.rstrip("/")
    return p.lower()
