import dayjs from "dayjs";
import relativeTime from "dayjs/plugin/relativeTime";
import utc from "dayjs/plugin/utc";
import duration from "dayjs/plugin/duration";
import { palette, severityColor } from "./theme";
import type { Severity } from "./types";

dayjs.extend(relativeTime);
dayjs.extend(utc);
dayjs.extend(duration);

export function fmtTs(ts: string | null | undefined): string {
  if (!ts) return "—";
  return dayjs(ts).format("YYYY-MM-DD HH:mm:ss");
}

export function fmtTime(ts: string | null | undefined): string {
  if (!ts) return "—";
  return dayjs(ts).format("HH:mm:ss");
}

export function fmtRelative(ts: string | null | undefined): string {
  if (!ts) return "—";
  return dayjs(ts).fromNow();
}

export function fmtDuration(fromTs: string | null | undefined, toTs: string | null | undefined): string {
  if (!fromTs || !toTs) return "—";
  const ms = dayjs(toTs).diff(dayjs(fromTs));
  if (ms < 1000) return `${ms}ms`;
  const s = Math.floor(ms / 1000);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${s % 60}s`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

export function fmtNumber(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString();
}

export function fmtCompact(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  if (Math.abs(n) >= 1e9) return (n / 1e9).toFixed(1) + "B";
  if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(1) + "M";
  if (Math.abs(n) >= 1e3) return (n / 1e3).toFixed(1) + "k";
  return String(n);
}

/**
 * CIDR membership check for the frontend — used to split external attackers
 * from internal/allowlisted traffic without a round-trip per row. Server-side
 * `is_allowlisted` is the source of truth; this mirrors it for display only.
 */
export function isInCidrs(ip: string, cidrs: string[]): boolean {
  if (!ip || cidrs.length === 0) return false;
  const ipParts = ip.split(".").map(Number);
  if (ipParts.length !== 4 || ipParts.some((p) => Number.isNaN(p) || p < 0 || p > 255)) {
    // IPv6 or malformed — fall back to exact-string match against CIDRs that
    // are just bare IPs or ::/0-style. Best-effort; the server check is
    // authoritative for enforcement.
    return cidrs.some((c) => c === ip);
  }
  const ipInt = ((ipParts[0] << 24) | (ipParts[1] << 16) | (ipParts[2] << 8) | ipParts[3]) >>> 0;
  for (const cidr of cidrs) {
    const [baseStr, prefixStr] = cidr.split("/");
    const baseParts = baseStr.split(".").map(Number);
    if (baseParts.length !== 4 || baseParts.some((p) => Number.isNaN(p))) continue;
    const baseInt = ((baseParts[0] << 24) | (baseParts[1] << 16) | (baseParts[2] << 8) | baseParts[3]) >>> 0;
    // Only IPv4 CIDRs handled here; others skipped.
    if (baseStr.includes(":")) continue;
    let prefix = 32;
    if (prefixStr !== undefined && prefixStr !== "") {
      prefix = Number.parseInt(prefixStr, 10);
      if (Number.isNaN(prefix) || prefix < 0 || prefix > 32) continue;
    }
    if (prefix === 0) return true;
    const mask = prefix === 32 ? 0xffffffff : (~0 << (32 - prefix)) >>> 0;
    if ((ipInt & mask) === (baseInt & mask)) return true;
  }
  return false;
}

export { palette, severityColor };
export type { Severity };
