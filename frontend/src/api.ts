/**
 * Backend API client. Wraps fetch with auth token handling and JSON parsing.
 */

import type {
  AlertsOverTimeBucket,
  AlertPublic,
  AttackCategoryOverTimeCell,
  AttackCategorySlice,
  AttackerLeaderRow,
  AttackerRow,
  AuditLogPublic,
  BlockCreate,
  BlockPublic,
  ChangePasswordPayload,
  GeoRow,
  HealthResponse,
  SystemInfoResponse,
  HttpEventPublic,
  HourDayHeatCell,
  LoginPayload,
  OverviewStats,
  Paginated,
  RulePublic,
  RuleUpdateBody,
  ScanFindingPublic,
  ScanRunPublic,
  ScanTriggerPayload,
  ServiceHealth,
  ServicePublic,
  ServiceTrafficPoint,
  SeverityTimeBucket,
  SignalPublic,
  StatusBreakdown,
  TimeBucket,
  TokenResponse,
} from "./types";

const TOKEN_KEY = "sentry_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(`/api${path}`, { ...init, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = j.detail || detail;
    } catch {
      // ignore JSON parse error
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  // health
  health: () => request<HealthResponse>("/healthz"),
  systemInfo: () => request<SystemInfoResponse>("/system/info"),

  // auth
  login: (body: LoginPayload) =>
    request<TokenResponse>("/auth/login", { method: "POST", body: JSON.stringify(body) }),
  me: () => request<{ id: string; email: string; role: string }>("/auth/me"),
  changePassword: (body: ChangePasswordPayload) =>
    request<{ status: string }>("/auth/change-password", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // services
  listServices: () => request<ServicePublic[]>("/services"),

  // events
  listEvents: (params: Record<string, string | number | undefined> = {}) =>
    request<Paginated<HttpEventPublic>>(`/events${qs(params)}`),

  // signals
  listSignals: (params: Record<string, string | number | undefined | string[]> = {}) =>
    request<Paginated<SignalPublic>>(`/signals${qs(params)}`),

  // blocks
  listBlocks: (params: Record<string, string | number | undefined | string[]> = {}) =>
    request<Paginated<BlockPublic>>(`/blocks${qs(params)}`),
  createBlock: (body: BlockCreate) =>
    request<BlockPublic[]>("/blocks", { method: "POST", body: JSON.stringify(body) }),
  unblock: (id: string) => request<{ status: string }>(`/blocks/${id}`, { method: "DELETE" }),

  // alerts
  listAlerts: (params: Record<string, string | number | undefined | string[]> = {}) =>
    request<Paginated<AlertPublic>>(`/alerts${qs(params)}`),
  ackAlert: (id: string) =>
    request<AlertPublic>(`/alerts/${id}/ack`, { method: "POST" }),
  ackAllAlerts: () => request<{ acked: number }>(`/alerts/ack-all`, { method: "POST" }),

  // rules
  listRules: () => request<RulePublic[]>("/rules"),
  updateRule: (id: string, body: RuleUpdateBody) =>
    request<RulePublic>(`/rules/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  resetRule: (id: string) =>
    request<RulePublic>(`/rules/${id}/reset`, { method: "POST" }),

  // scans
  listScanRuns: (params: Record<string, string | number | undefined | string[]> = {}) =>
    request<Paginated<ScanRunPublic>>(`/scans/runs${qs(params)}`),
  getScanRun: (id: string) => request<ScanRunPublic>(`/scans/runs/${id}`),
  listScanRunFindings: (id: string) => request<ScanFindingPublic[]>(`/scans/runs/${id}/findings`),
  listScanFindings: (params: Record<string, string | number | undefined | string[]> = {}) =>
    request<Paginated<ScanFindingPublic>>(`/scans/findings${qs(params)}`),
  scanTargets: () => request<{ targets: string[] }>(`/scans/targets`),
  triggerScan: (body: ScanTriggerPayload) =>
    request<ScanRunPublic>(`/scans/runs`, { method: "POST", body: JSON.stringify(body) }),
  cancelScan: (id: string) =>
    request<ScanRunPublic>(`/scans/runs/${id}/cancel`, { method: "POST" }),

  // audit
  listAudit: (params: Record<string, string | number | undefined> = {}) =>
    request<Paginated<AuditLogPublic>>(`/audit${qs(params)}`),

  // aggregate
  overview: (minutes = 1440) =>
    request<OverviewStats>(`/aggregate/overview?minutes=${minutes}`),
  eventsRate: (minutes = 1440) =>
    request<{ items: TimeBucket[]; minutes: number }>(`/aggregate/events-rate?minutes=${minutes}`),
  topAttackers: (minutes = 1440, limit = 20) =>
    request<AttackerRow[]>(`/aggregate/top-attackers?minutes=${minutes}&limit=${limit}`),
  attackCategories: (minutes = 1440) =>
    request<AttackCategorySlice[]>(`/aggregate/attack-categories?minutes=${minutes}`),
  servicesHealth: (minutes = 60) =>
    request<ServiceHealth[]>(`/aggregate/services-health?minutes=${minutes}`),

  // analytics
  eventsBySeverity: (minutes = 1440, bucketMinutes = 15) =>
    request<SeverityTimeBucket[]>(
      `/aggregate/events-by-severity?minutes=${minutes}&bucket_minutes=${bucketMinutes}`
    ),
  attacksHeatmap: (minutes = 10080) =>
    request<HourDayHeatCell[]>(`/aggregate/attacks-heatmap?minutes=${minutes}`),
  alertsOverTime: (days = 30) =>
    request<AlertsOverTimeBucket[]>(`/aggregate/alerts-over-time?days=${days}`),
  servicesTraffic: (minutes = 60, bucketMinutes = 5) =>
    request<ServiceTrafficPoint[]>(
      `/aggregate/services-traffic?minutes=${minutes}&bucket_minutes=${bucketMinutes}`
    ),
  attackLeaders: (minutes = 1440, limit = 15) =>
    request<AttackerLeaderRow[]>(`/aggregate/attack-leaders?minutes=${minutes}&limit=${limit}`),
  attackCategoriesOverTime: (minutes = 1440, bucketMinutes = 60) =>
    request<AttackCategoryOverTimeCell[]>(
      `/aggregate/attack-categories-over-time?minutes=${minutes}&bucket_minutes=${bucketMinutes}`
    ),
  statusBreakdown: (minutes = 1440) =>
    request<StatusBreakdown[]>(`/aggregate/status-breakdown?minutes=${minutes}`),
  topCountries: (minutes = 1440, limit = 12) =>
    request<GeoRow[]>(`/aggregate/top-countries?minutes=${minutes}&limit=${limit}`),
};

function qs(params: Record<string, unknown>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) {
      for (const item of v) sp.append(k, String(item));
    } else {
      sp.set(k, String(v));
    }
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export { ApiError };
