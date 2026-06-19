/**
 * TypeScript mirrors of the backend Pydantic schemas. Kept hand-written (not
 * auto-generated) for v1; can swap to openapi-typescript later.
 */

export type Severity = "info" | "low" | "medium" | "high" | "critical";
export type BlockStatus =
  | "pending_apply"
  | "active"
  | "pending_remove"
  | "expired"
  | "failed";
export type AlertStatus = "firing" | "resolved" | "acknowledged" | "suppressed";

export interface UserPublic {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserPublic;
}

export interface ServicePublic {
  id: string;
  name: string;
  description: string | null;
  log_source_type: string;
  enforcement_type: string;
  color: string;
  is_active: boolean;
  allow_paths: string[];
  created_at: string;
  updated_at: string;
}

export interface HttpEventPublic {
  id: number;
  ts: string;
  service_id: string;
  client_ip: string;
  method: string;
  path: string;
  path_normalized: string;
  status: number;
  bytes_sent: number;
  user_agent: string;
  user_agent_category: string;
  referer: string | null;
}

export interface SignalPublic {
  id: number;
  ts: string;
  rule_id: string;
  service_id: string;
  client_ip: string | null;
  http_event_id: number | null;
  severity: Severity;
  message: string;
  evidence: Record<string, unknown>;
  auto_block: boolean;
}

export interface RulePublic {
  id: string;
  slug: string;
  name: string;
  description: string;
  category: string;
  default_severity: Severity;
  default_auto_block: boolean;
  default_alert: boolean;
  default_ttl_hours: number;
  params_schema: Record<string, unknown>;
  params: Record<string, unknown>;
  overrides: RuleOverrides;
  is_enabled: boolean;
  hits_24h: number;
}

export interface RuleOverrides {
  severity?: Severity;
  auto_block?: boolean;
  alert?: boolean;
  ttl_hours?: number;
}

export interface RuleUpdateBody {
  is_enabled?: boolean;
  params?: Record<string, unknown>;
  severity?: Severity;
  auto_block?: boolean;
  alert?: boolean;
  ttl_hours?: number;
}

export interface BlockPublic {
  id: string;
  client_ip: string;
  service_id: string;
  reason: string;
  source: string;
  severity: Severity;
  status: BlockStatus;
  rule_id: string | null;
  created_by_user_id: string | null;
  created_at: string;
  expires_at: string | null;
  applied_at: string | null;
  removed_at: string | null;
  last_error: string | null;
  last_retry_at: string | null;
}

export interface AlertPublic {
  id: string;
  ts: string;
  alert_key: string;
  rule_id: string | null;
  severity: Severity;
  title: string;
  body: string;
  signal_ids: number[];
  client_ip: string | null;
  service_id: string | null;
  status: AlertStatus;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  first_signal_ts: string | null;
  last_signal_ts: string | null;
}

export interface AuditLogPublic {
  id: number;
  ts: string;
  actor_user_id: string | null;
  actor_kind: string;
  action: string;
  target_type: string;
  target_id: string;
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  request_ip: string | null;
  correlation_id: string | null;
}

export interface OverviewStats {
  events_24h: number;
  signals_24h: number;
  active_blocks: number;
  firing_alerts: number;
  pending_blocks: number;
  health_score: number;
  enforcement_lag_p95_seconds: number | null;
}

export interface TimeBucket {
  ts: string;
  count: number;
}

export interface AttackerRow {
  client_ip: string;
  hits: number;
  signals: number;
  severity_max: Severity | null;
  last_seen: string;
  blocked: boolean;
}

export interface AttackCategorySlice {
  category: string;
  count: number;
}

// ---------------------------------------------------------------------------
// Analytics — rich visualization payloads
// ---------------------------------------------------------------------------

export interface SeverityTimeBucket {
  ts: string;
  info: number;
  low: number;
  medium: number;
  high: number;
  critical: number;
}

export interface HourDayHeatCell {
  day_of_week: number; // 0..6 (Mon..Sun)
  hour: number; // 0..23
  count: number;
}

export interface AlertsOverTimeBucket {
  ts: string;
  firing: number;
  acknowledged: number;
  resolved: number;
}

export interface ServiceTrafficPoint {
  service_id: string;
  name: string;
  color: string;
  ts: string;
  count: number;
}

export interface AttackerLeaderRow {
  client_ip: string;
  hits: number;
  signals: number;
  severity_max: Severity | null;
  blocked: boolean;
  last_seen: string;
}

export interface AttackCategoryOverTimeCell {
  ts: string;
  category: string;
  count: number;
}

export interface StatusBreakdown {
  cls: string; // "2xx", "3xx", ...
  count: number;
  pct: number;
}

export interface GeoRow {
  country: string;
  count: number;
}

export interface ServiceHealth {
  service_id: string;
  name: string;
  color: string;
  is_active: boolean;
  events_1h: number;
  blocks: number;
  last_reload_ok: boolean | null;
  last_error: string | null;
}

export interface Pagination {
  total: number;
  limit: number;
  offset: number;
}

export interface Paginated<T> {
  items: T[];
  pagination: Pagination;
}

export interface BlockCreate {
  ip: string;
  service_ids: string[];
  everywhere: boolean;
  ttl_hours: number | null;
  reason: string;
}

export interface HealthResponse {
  status: "ok" | "degraded" | "down";
  database: boolean;
  redis: boolean;
  version: string;
}

export interface SystemInfoResponse {
  allowlist_networks: string[];
  retention_days: number;
  block_default_ttl_hours: number;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface ChangePasswordPayload {
  current_password: string;
  new_password: string;
}

// ---------------------------------------------------------------------------
// Scans
// ---------------------------------------------------------------------------

export type ScanStatus = "pending" | "running" | "completed" | "failed" | "cancelled";
export type ScanCheckName = "http_probe" | "port_scan" | "tls";

export interface ScanRunPublic {
  id: string;
  ts: string;
  triggered_by: string;
  triggered_by_user_id: string | null;
  status: ScanStatus;
  targets: string[];
  checks: string[];
  started_at: string | null;
  finished_at: string | null;
  findings_count: number;
  targets_done: number;
  targets_total: number;
  last_error: string | null;
}

export interface ScanFindingPublic {
  id: string;
  run_id: string;
  ts: string;
  target: string;
  check: string;
  severity: Severity;
  title: string;
  detail: string;
  evidence: Record<string, unknown>;
}

export interface ScanTriggerPayload {
  targets?: string[];
  checks?: ScanCheckName[];
}
