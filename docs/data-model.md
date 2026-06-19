# Data Model

Schemas for every persistent entity in Homelab Sentry. SQL shown is illustrative Postgres; the actual ORM (SQLAlchemy 2.0 async) will mirror these exactly. All timestamps are `TIMESTAMPTZ`, stored UTC, localized in the UI.

The model is intentionally narrow: **events in, signals out, blocks applied, alerts surfaced.** Nothing else.

---

## Entity overview

```
┌─────────────┐    emits      ┌─────────────┐  matched-by   ┌──────────┐
│ http_events │ ────────────▶ │   signals   │ ◀───────────  │  rules   │
└─────────────┘               └──────┬──────┘               └──────────┘
                                     │
                          triggers   │
              ┌──────────────────────┼──────────────────────┐
              ▼                      ▼                      ▼
       ┌────────────┐         ┌────────────┐         ┌────────────┐
       │  alerts    │         │  ip_blocks │ ◀─────  │ audit_log  │
       └────────────┘         └──────┬─────┘         └────────────┘
                                     │ applied to
                              ┌──────▼──────┐
                              │  services   │
                              └─────────────┘

  ┌────────────┐  ┌─────────────┐  ┌──────────────────┐
  │   users    │  │ api_tokens  │  │ rule_state       │  (per-rule counters / windows)
  └────────────┘  └─────────────┘  └──────────────────┘
```

---

## Tables

### `services`

A service you expose publicly (e.g. "stocker", "grafana", "gitea").

| Column | Type | Notes |
|---|---|---|
| `id` | `UUID` PK | |
| `name` | `TEXT UNIQUE` | "stocker" — used in rules and UI |
| `description` | `TEXT` | |
| `log_source_type` | `TEXT` | `nginx_file`, `nginx_docker`, `caddy_file`, `api` |
| `log_source_config` | `JSONB` | `{"path": "/var/log/nginx/access.log"}` or `{"container": "stock-frontend"}` |
| `enforcement_type` | `TEXT` | `nginx_deny_conf`, `caddy`, `none` |
| `enforcement_config` | `JSONB` | `{"deny_conf_path": "...", "reload_cmd": "docker exec nginx nginx -s reload"}` |
| `color` | `TEXT` | UI hint, e.g. `"#2962FF"` |
| `is_active` | `BOOL` | soft-disable: stops ingest + enforcement |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | |

Services are **config**, not telemetry. Backed by `config/services.yaml` at boot; the table exists for join convenience and live edits via UI.

---

### `http_events` (TimescaleDB hypertable)

One row per normalized HTTP request, across all services. Hypertable partitioned by `ts` (1-day chunks typically).

| Column | Type | Notes |
|---|---|---|
| `id` | `BIGSERIAL` | |
| `ts` | `TIMESTAMPTZ` NOT NULL | request time (from log line, parsed) |
| `service_id` | `UUID` NOT NULL FK → services | |
| `client_ip` | `INET` NOT NULL | parsed; IPv4 or IPv6 |
| `client_ip_country` | `TEXT` | geo-IP enrichment, nullable |
| `method` | `TEXT` | `GET`, `POST`, ... |
| `path` | `TEXT` | the request path, **un-normalized** (we need the exact `/.git/config`) |
| `path_normalized` | `TEXT` | lowercased, trailing slash stripped, query stripped — for grouping |
| `status` | `SMALLINT` | HTTP status code |
| `bytes_sent` | `INTEGER` | response body bytes (from log) |
| `user_agent` | `TEXT` | |
| `user_agent_category` | `TEXT` | `browser`, `scanner_l9scan`, `crawler_claude`, `library_curl`, `unknown` |
| `referer` | `TEXT` | nullable |
| `xff_chain` | `TEXT[]` | raw X-Forwarded-For entries, for forensics |
| `extra` | `JSONB` | service-specific extras (e.g. FastAPI trace id) |

**Indexes:** `(service_id, ts DESC)`, `(client_ip, ts DESC)`, GIN on `path` for `LIKE`-style probes, GIN on `extra`.

**Retention:** raw events kept hot for 30 days; downsampled to 5-min aggregates (`http_event_aggregates`) for 1-year history. A retention job drops old chunks. Configurable per service.

**Why store raw events at all:** the motivating investigation showed scanner patterns were only visible by re-reading the *paths* they tried. Aggregates lose that. We keep raw for a bounded window.

---

### `rules`

Detection rules (see [detection-rules.md](detection-rules.md) for the catalog). The rule *code* lives in the repo (`backend/rules/*.py`); this table holds metadata + enabled state + per-deployment tuning.

| Column | Type | Notes |
|---|---|---|
| `id` | `UUID` PK | |
| `slug` | `TEXT UNIQUE` | `cve-probe-actuator-env` |
| `name` | `TEXT` | "Spring Boot Actuator env disclosure probe" |
| `description` | `TEXT` | |
| `category` | `TEXT` | `cve_probe`, `scanner_ua`, `auth_abuse`, `rate_burst`, `geo`, `custom` |
| `default_severity` | `TEXT` | `info`, `low`, `medium`, `high`, `critical` |
| `default_auto_block` | `BOOL` | should matches auto-block? |
| `default_alert` | `BOOL` | should matches raise an alert? |
| `default_ttl_hours` | `INTEGER` | auto-expire blocks from this rule after N hours |
| `params_schema` | `JSONB` | JSON Schema for tunables (thresholds, paths) |
| `params` | `JSONB` | current values, validated against `params_schema` |
| `is_enabled` | `BOOL` default true | |
| `source_version` | `TEXT` | git sha of the rule code this metadata applies to |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | |

---

### `rule_state`

Per-rule working state that needs to persist across worker restarts (sliding window counters, last-seen values). Stored as opaque JSON keyed by `(rule_id, key)`. Rules are responsible for serializing their own state.

| Column | Type |
|---|---|
| `rule_id` | `UUID` FK → rules |
| `key` | `TEXT` | e.g. `"ip:164.92.107.174"` or `"global"` |
| `state` | `JSONB` |
| `updated_at` | `TIMESTAMPTZ` |
| PK: `(rule_id, key)` | |

---

### `signals`

Every rule match. Cheap to write, queried heavily by the dashboard.

| Column | Type | Notes |
|---|---|---|
| `id` | `BIGSERIAL` | |
| `ts` | `TIMESTAMPTZ` NOT NULL | when signal was raised |
| `rule_id` | `UUID` NOT NULL FK → rules | |
| `service_id` | `UUID` NOT NULL FK → services | |
| `client_ip` | `INET` | the offending IP (nullable for IP-less rules) |
| `http_event_id` | `BIGINT` | FK to `http_events.id`, nullable (some signals are aggregates) |
| `severity` | `TEXT` | the actual severity used for this match |
| `message` | `TEXT` | human-readable, e.g. "Probed `/actuator/env` — Spring Boot disclosure scan" |
| `evidence` | `JSONB` | rule-specific: matched path, threshold hit, correlated events |
| `auto_block` | `BOOL` | did this match trigger a block? |
| `alert_key` | `TEXT` | dedup key (see alerts) |

Hypertable on `ts`. Indexes: `(client_ip, ts DESC)`, `(rule_id, ts DESC)`, `(severity, ts DESC)`.

---

### `ip_blocks`

The source of truth for "is this IP blocked, on which service, since when, by whom."

| Column | Type | Notes |
|---|---|---|
| `id` | `UUID` PK | |
| `client_ip` | `INET` NOT NULL | |
| `service_id` | `UUID` NOT NULL FK → services | `NULL` interpreted as "all services"? — no, explicit `__all__` row instead. See note below. |
| `reason` | `TEXT` | free text / rule slug |
| `rule_id` | `UUID` FK → rules | nullable; set if auto-blocked by a rule |
| `source` | `TEXT` | `auto`, `manual` |
| `severity` | `TEXT` | copied from triggering signal |
| `status` | `TEXT` | `pending_apply`, `active`, `pending_remove`, `expired`, `failed` |
| `created_by_user_id` | `UUID` FK → users | nullable for auto-blocks |
| `created_at` | `TIMESTAMPTZ` | |
| `expires_at` | `TIMESTAMPTZ` | nullable = never expires |
| `applied_at` | `TIMESTAMPTZ` | when enforcement worker confirmed the reload |
| `removed_at` | `TIMESTAMPTZ` | |
| `last_error` | `TEXT` | last enforcement failure reason |
| `last_retry_at` | `TIMESTAMPTZ` | |
| Unique: `(client_ip, service_id)` where `status IN ('pending_apply','active')` | | one active block per (ip, service) |

**"All services" handling:** we don't use a `NULL` service_id (NULL semantics bite). Instead a sentinel service row `__all__` exists, and the enforcement worker for service X renders `__all__` blocks plus X-specific blocks.

**Lifecycle states:** see [enforcement.md](enforcement.md#lifecycle) for the state machine and how each transition maps to enforcement worker behavior.

---

### `alerts`

When a signal (or batch of correlated signals) is worth telling a human about. **Deduplicated** by `alert_key` within a window so a 31-probe scan burst produces one alert, not 31.

| Column | Type | Notes |
|---|---|---|
| `id` | `UUID` PK | |
| `ts` | `TIMESTAMPTZ` | |
| `alert_key` | `TEXT` | dedup key, e.g. `"cve-probe:164.92.107.174:stocker"` |
| `rule_id` | `UUID` FK → rules | |
| `severity` | `TEXT` | |
| `title` | `TEXT` | "Scanner wave from 164.92.107.174 on stocker" |
| `body` | `TEXT` | markdown body, with evidence + recent signals |
| `signal_ids` | `BIGINT[]` | signals rolled into this alert |
| `client_ip` | `INET` | nullable |
| `service_id` | `UUID` | nullable |
| `status` | `TEXT` | `firing`, `resolved`, `acknowledged`, `suppressed` |
| `acknowledged_by` | `UUID` FK → users | nullable |
| `acknowledged_at` | `TIMESTAMPTZ` | |
| `first_signal_ts` | `TIMESTAMPTZ` | |
| `last_signal_ts` | `TIMESTAMPTZ` | updated as dedup extends |
| `notification_state` | `JSONB` | `{"slack": {"sent_at": ...}, "email": {...}}` |
| Unique: `(alert_key)` where `status='firing'` | | one firing alert per key |

A scheduled task resolves alerts (`status='firing'`, no new signal for N minutes → `resolved`).

---

### `users` and `api_tokens`

Local user store. v1: username + bcrypt password. v2: OIDC. JWT sessions.

`users`: `id`, `email`, `password_hash`, `role` (`admin`, `viewer`), `is_active`, `created_at`, `last_login_at`.

`api_tokens`: `id`, `user_id`, `token_hash` (sha256), `name`, `last_used_at`, `expires_at`, `created_at`. For programmatic admin (e.g. a CLI to block IPs from another script).

---

### `audit_log`

Every state-changing action — block, unblock, rule enable/disable, config edit, login — gets an entry. The bedrock of "what did we do and why."

| Column | Type |
|---|---|
| `id` | `BIGSERIAL` |
| `ts` | `TIMESTAMPTZ` |
| `actor_user_id` | `UUID` nullable (null for system actions) |
| `actor_kind` | `TEXT` — `user`, `system`, `rule` |
| `action` | `TEXT` — `block.create`, `block.expire`, `rule.disable`, `auth.login`, ... |
| `target_type` | `TEXT` — `ip_block`, `rule`, `service`, ... |
| `target_id` | `TEXT` |
| `before` | `JSONB` |
| `after` | `JSONB` |
| `request_ip` | `INET` nullable |
| `correlation_id` | `UUID` |

Append-only. No updates, no deletes. Retained indefinitely (small relative to events).

---

## Enums / shared types

### Severity

`info < low < medium < high < critical`

Used for: signal classification, alert filtering, UI color coding, and (loosely) the default TTL of resulting blocks.

### Rule categories

| Category | Example | Typical auto-block |
|---|---|---|
| `cve_probe` | `/actuator/env`, `/.env`, `/console/` | yes, short TTL |
| `scanner_ua` | `l9scan`, `masscan`, `nmap` UA | yes, short TTL |
| `auth_abuse` | repeated 401s in a window | yes, medium TTL |
| `rate_burst` | N requests/sec from one IP | optional |
| `geo` | request from sanctioned country | depends |
| `custom` | user-defined | per-rule |

---

## Constraints & invariants

1. **One active block per (ip, service).** Re-blocking updates the existing row (extends TTL, updates reason).
2. **`http_events` is append-only.** No edits; corrections write a new row.
3. **`audit_log` is append-only.** Period.
4. **Signals never reference a row by anything that can be deleted out from under them.** Use `BIGINT` event ids and UUIDs; cascade behavior is RESTRICT.
5. **Severity never decreases on update.** Re-evaluating a rule for an IP already in a higher-severity block does not weaken it; admin must explicitly downgrade.
6. **Expiry is monotonic.** `expires_at` can be extended but never silently shortened by automation (only by explicit admin action).
