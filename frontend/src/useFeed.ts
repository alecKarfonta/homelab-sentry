import { useEffect, useRef, useState } from "react";
import { getToken } from "./api";

/**
 * WebSocket hook with reconnect + backoff. Sends the bearer token as a
 * `?token=` query param (FastAPI accepts it from the request; in v1 we also
 * permit unauthenticated reads for simplicity inside a homelab).
 */
export function useFeed(channel: "feed" | "alerts") {
  const [messages, setMessages] = useState<unknown[]>([]);
  const [connected, setConnected] = useState(false);
  const [lagged, setLagged] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<number>(1);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const token = getToken();
      const url = `${proto}//${window.location.host}/ws/${channel}${token ? `?token=${encodeURIComponent(token)}` : ""}`;
      const ws = new WebSocket(url);
      socketRef.current = ws;

      ws.onopen = () => {
        if (cancelled) return;
        setConnected(true);
        setLagged(false);
        reconnectRef.current = 1;
      };
      ws.onmessage = (ev) => {
        if (cancelled) return;
        try {
          const data = JSON.parse(ev.data);
          if (data && data.type === "lag") {
            setLagged(true);
            return;
          }
          setLagged(false);
          setMessages((prev) => {
            // Cap in-memory buffer so we don't blow the heap.
            const cap = 1000;
            const next = [...prev, data];
            if (next.length > cap) return next.slice(next.length - cap);
            return next;
          });
        } catch {
          // ignore malformed message
        }
      };
      ws.onclose = () => {
        if (cancelled) return;
        setConnected(false);
        const delay = Math.min(30000, 1000 * reconnectRef.current);
        reconnectRef.current = Math.min(reconnectRef.current * 2, 30);
        timer = setTimeout(connect, delay);
      };
      ws.onerror = () => {
        try { ws.close(); } catch { /* ignore */ }
      };
    };

    connect();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      if (socketRef.current) {
        try { socketRef.current.close(); } catch { /* ignore */ }
      }
    };
  }, [channel]);

  return { messages, connected, lagged };
}
