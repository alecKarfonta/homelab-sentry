# Architecture

This document describes the components of Homelab Sentry, what each one owns, how data flows between them, and why the system has this shape. Read this before the other docs — everything else assumes you understand the responsibilities here.

---

## TL;DR diagram

```
                          ┌─────────────────────────────────────────┐
   Your public services   │  nginx (stocker)  nginx (grafana)  ...  │
   (each behind nginx)    └──────────────────┬──────────────────────┘
                          access logs (tailed)│
                          ┌──────────────────▼──────────────────────┐
                          │           INGEST WORKERS                │
                          │  (one tailer per log source)            │
                          │  parse → normalize → publish events     │
                          └──────────────────┬──────────────────────┘
                                             │ raw HTTP events
                          ┌──────────────────▼──────────────────────┐
                          │              EVENT BUS                  │
                          │            (Redis streams)              │
                          └───┬──────────────┬──────────────────────┘
                              │              │
              ┌───────────────▼──┐    ┌──────▼──────────────┐
              │  RULE ENGINE     │    │  PERSISTENCE        │
              │  evaluates each  │    │  Postgres +         │
              │  event against   │    │  TimescaleDB        │
              │  detection rules │    │  (events, blocks,   │
              │  → emits signals │    │   alerts, services) │
              └───────┬──────────┘    └─────────────────────┘
                      │ signals (alerts, auto-blocks)
              ┌───────▼──────────────────────────────────────┐
              │  ACTION DISPATCHER                           │
              │  - writes to ip_blocks table                 │
              │  - kicks enforcement jobs                    │
              │  - fires alert notifications                 │
              └───────┬──────────────────────────────────────┘
                      │ block / unblock
              ┌───────▼──────────────────────────────────────┐
              │  ENFORCEMENT WORKERS                         │
              │  per-service: writes deny.conf, reloads nginx│
              └──────────────────────────────────────────────┘

                              ┌──────────────────────┐
                              │   API (FastAPI)      │  ←─── admin auth
                              │   - read endpoints   │
                              │   - block / unblock  │
                              │   - rule mgmt        │
                              └──────────┬───────────┘
                                         │
                              ┌──────────▼───────────┐
                              │  Frontend (React)    │
                              │  Dashboard + actions │
                              └──────────────────────┘
```

---

## Components

### 1. Ingest workers (the eyes)

One async Python worker per log source. Each tails a file (via a position-aware tail, surviving restarts) or polls an API, normalizes lines into a common event schema, and publishes to a Redis stream.

**Why one worker per source:** log formats differ (nginx default vs nginx JSON, Caddy, app-specific); isolating parsers keeps each one simple and lets one bad parser not stall the others. Position-aware tailing means restarts don't lose data or re-read.

**Log sources we'll support (phased):**
- v1: nginx access logs (default `combined` + JSON formats) — covers the immediate need.
- v2: app-level logs (FastAPI, generic JSON), syslog.
- v3: cloud / proxy APIs (Cloudflare, Tailscale), journalctl.

**Output:** `events` stream on Redis, one message per normalized HTTP event.

### 2. Event bus (Redis Streams)

Redis Streams, not pub/sub. We need consumer-group semantics: multiple rule-engine workers can read independently, recover from crashes without losing messages (acknowledgment), and replay history when a new rule is added.

**Why not just a Python queue in-process:** ingest and rule evaluation must be decoupled so a flood of events (like the 01:35 UTC scanner burst we saw) can't starve the API or the enforcement path. Streams also give us replay — see [Detection rules](detection-rules.md#backfilling).

### 3. Rule engine (the brain)

Async workers reading the `events` stream. For each event, evaluates a configured set of rules. Rules emit **signals** — structured messages saying "this event matched pattern X, severity Y". A signal may trigger:
- nothing (just recorded, surfaced in the UI)
- an **alert** (notification dispatched)
- an **auto-block** (writes to `ip_blocks`, kicks enforcement)

Rules are composable Python objects (event → list of signals). See [detection-rules.md](detection-rules.md) for the actual catalog.

**Why a real engine, not just regex on ingest:** because rules need *state* and *context*. "IP with 5 distinct anon IDs in 24h" requires a counter, not a regex match. "Same IP probing `.env` then `.git/config` within 60s" requires correlation. Decoupling this from ingest lets rules be rich without bloating the parser.

### 4. Persistence (Postgres + TimescaleDB)

- **Postgres (relational):** services, rules, ip_blocks, alerts, users, audit_log.
- **TimescaleDB hypertables (time-series):** `http_events` (every normalized request), `signals` (rule matches). Hypertables give us fast time-windowed queries ("top attacker IPs in the last hour") without manual partitioning.

**Why not Elasticsearch:** the homelab is already running ELK and it's heavy. Postgres + Timescale handles homelab volume (millions of events/day, not billions) with one less moving part and uses a query language the rest of the stack already speaks.

### 5. Action dispatcher

A worker that consumes the `signals` stream. For signals flagged `auto_block` or `alert`:
- writes/updates `ip_blocks` (idempotent on ip+service),
- enqueues enforcement jobs,
- enqueues alert jobs (deduped per `alert_key` so we don't spam).

### 6. Enforcement workers (the hands)

One per *service*, because enforcement is service-specific (nginx reload on host A vs Caddy reload on host B). A worker:
1. Reads its service's pending block diffs from Postgres.
2. Renders the service's deny-list config template (e.g. `sentry-deny.conf`).
3. Writes the file (volume mount or SSH/scp).
4. Triggers a reload (`nginx -s reload` via a bound binary or `docker exec`).
5. Records the action in `audit_log` and marks the diff applied.

See [enforcement.md](enforcement.md) for the full design including failure modes, partial-block states, and rollback.

### 7. API (FastAPI)

Read endpoints for the dashboard, plus write endpoints for admin actions (block, unblock, rule enable/disable, ack alerts). Auth via a small local user table (bcrypt) + JWT; future option to federate against the homelab's existing auth.

### 8. Frontend (React + TS + MUI)

Dark-theme dashboard. See [ui-design.md](ui-design.md). Real-time via WebSocket (events stream fan-out) and Server-Sent Events for alert toasts.

---

## Key data flows

### A. A scanner hits nginx, gets blocked automatically

```
1. Attacker (164.92.107.174) GET /.env on stocker
2. nginx access log gains a line
3. stocker ingest worker tails it, publishes normalized event
4. Rule engine evaluates; "CVE/exploit path probe" rule matches
5. Signal emitted: severity=high, auto_block=true, alert=true
6. Action dispatcher:
   - upserts ip_blocks (164.92.107.174, service=stocker, blocked=true)
   - enqueues stocker enforcement job
   - enqueues Slack alert
7. Stocker enforcement worker renders sentry-deny.conf, reloads nginx
8. Subsequent requests from 164.92.107.174 → 403 at the edge
9. UI shows: live event, new block, alert toast
```

Total wall-clock target: under 2 seconds from log line to reload.

### B. Admin manually blocks an IP from the UI

```
1. Admin clicks "Block" on an IP in the dashboard
2. API POST /api/blocks  { ip, services: ['stocker','grafana'], reason, ttl }
3. API writes ip_blocks, enqueues enforcement jobs per service
4. Enforcement workers apply as above
5. UI optimistic update; refreshes from /api/blocks
```

### C. A block expires

Auto-expiry via the `expires_at` column. A scheduled Celery beat task picks up rows where `expires_at < now() AND status='active'`, flips them to `expired`, and enqueues enforcement jobs (which now render the IP *out* of the deny-list and reload). This is the self-healing path — see [enforcement.md](enforcement.md#lifecycle).

---

## Why this shape (vs. alternatives we considered)

| Decision | Alternative considered | Why we chose what we chose |
|---|---|---|
| Tailed logs as primary source | SNMP/NetFlow from the router | Logs have the request path, user-agent, status code — exactly the signal scanners expose themselves with. NetFlow is connection-level only. |
| Redis Streams between stages | Direct in-process function calls | Decouples bursty ingest from rule eval; survives restarts; enables replay when rules change. |
| Postgres + Timescale | Elasticsearch | ELK is already running and is heavy. Homelab volume fits comfortably in PG; one fewer cluster to babysit. |
| Per-service enforcement workers | One global enforcer | Each service may live on a different host with different reload mechanics. Per-service keeps failure isolated. |
| Generate deny-list + reload nginx | Make Sentry the reverse proxy itself | Being the proxy (v3 goal) is the strongest end state but means re-architecting how services are exposed. v1/v2 ship value without that disruption. |
| Rules in Python, not YAML/DSL | Custom YAML rule language | Rules need state and correlation (cross-event, cross-time). YAML DSLs grow a half-broken scripting language. Python is composable and debuggable. (Rule *metadata* — enabled, severity, tags — lives in YAML/DB.) |

---

## Non-goals (for v1/v2)

To keep scope honest, the following are explicitly out of scope until v3+:

- Being the reverse proxy itself (we generate configs and reload *your* existing nginx in v1/v2).
- TLS termination / certificate management (use Caddy/Let's Encrypt externally).
- Full WAF with body inspection / regex on payloads (we operate on metadata: path, UA, status, rate).
- Threat intel *feeds* integration (we will enrich with geo-IP and a static bad-actor list; commercial feeds come later).
- Mobile app (responsive web only).
- Multi-tenant / SaaS (single-homelab, single-admin-team).

---

## Cross-cutting concerns

**Authz model:** single admin role in v1. Read-only viewer role added in v2. Audit log records every state-changing action (who, when, what, before/after).

**Time handling:** everything in UTC at the data layer; UI localizes. Timestamps are `TIMESTAMPTZ`. Critical for correlating across services in different timezones (yes, even in one homelab — Docker containers drift).

**Config vs. data:** what *you* run (services, log paths, reload commands) is config (`config/services.yaml`). What *happens* (events, blocks, alerts) is data (Postgres). Config is version-controlled; data is backed up.

**Backpressure:** if rule eval falls behind ingest, we never block ingest (which would lose tail position). Instead, ingest always advances; rule eval catches up. The UI shows lag. If lag exceeds a threshold, we surface a warning — slow rule eval is a problem worth seeing.

**Failure modes:**
- Ingest worker dies → supervisor restarts; position file means no data loss.
- Redis down → ingest falls back to writing directly to Postgres (slower, no real-time), rule eval pauses. Explicit degraded mode, surfaced in UI.
- Postgres down → everything stops. We don't pretend to keep working with no source of truth.
- Enforcement worker can't reload nginx → block stays "pending" in `ip_blocks` with last_error; UI shows it; alert fires.
