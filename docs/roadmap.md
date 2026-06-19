# Roadmap

A phased plan that ships value early and grows toward the world-class vision. Each phase is independently useful — you can stop at any phase and have something real. Phases are scoped so v1 lands in days, v2 in weeks, v3 in months.

The MVP-first ordering is deliberate: the thing that motivated this project (visibility into scanner traffic + a button to block IPs) must be the first thing that works.

---

## Guiding principles

1. **Working software over comprehensive software.** A thin MVP that ingests nginx logs and lets you block IPs from a UI beats a feature-rich design doc on disk. Ship v1, dogfood it, then build v2 with real usage data.
2. **Each phase's scope is fixed at phase start.** New ideas go into a v(N+1) backlog so they don't bloat the current phase.
3. **Vertical slices.** Every phase delivers end-to-end functionality (ingest → detect → UI → enforce) at increasing fidelity, not horizontal layers (all parsers first, then all rules, then all UI).
4. **No fake data after v1.** v1 itself ships real ingest. From then on, every feature is dogfooded on real homelab traffic before merge.
5. **Breaking changes are explicit.** DB migrations are versioned; the API version bumps on breaking changes. Within a phase, we don't break things.

---

## v0 — Skeleton + design (this PR)

**Status:** this is what we just landed. Repo, README, license, the eight design docs.

**Deliverable:** an agreed-upon architecture that anyone (future you, a contributor, an LLM agent) can implement against without re-deciding fundamentals.

**Done when:** the docs are reviewed and the tech-stack / enforcement / scope questions are settled.

---

## v1 — MVP: see scanner traffic, block IPs (target: ~1 week of dev)

**Goal:** reproduce the motivating investigation *live* — see the same scanner traffic you found by hand, displayed in a dashboard, with one-click block. Single service (stocker) is enough; multi-service comes in v2.

### v1 scope (locked)

**Backend:**
- FastAPI app skeleton: routers for events, signals, blocks, services, auth.
- Postgres schema (no TimescaleDB yet — plain tables with indexes; we migrate to hypertables when volume warrants).
- Redis for ingest streams + worker queues.
- **Ingest:** one nginx access-log tailer. Supports the default `combined` log format plus the JSON variant. Position-aware (survives restart).
- **Detection:** three rules only:
  - `cve-probe-path` (full default path list from detection-rules.md)
  - `scanner-useragent` (default UA substring list)
  - `rate-burst-ip` (defaults from detection-rules.md, no auto-block)
- **Action dispatcher:** writes to `ip_blocks`, kicks enforcement jobs.
- **Enforcement:** one nginx-deny-conf worker for stocker. Atomic write + `nginx -t` + `nginx -s reload`. Lockout-prevention on allowlist.
- **Auth:** single admin user (bcrypt + JWT), bootstrapped from env. No viewer role yet.
- **WebSocket:** `/ws/feed` for live events/signals; `/ws/alerts` for toasts.

**Frontend:**
- Dark-theme shell (MUI), 9-screen layout from ui-design.md.
- **Working screens:** Overview, Live, Attackers (with IP detail drawer), Blocks (with block dialog), Audit. Settings limited to allowlist + password.
- **Lighter v1 versions of:** Alerts (inline list, no Slack/email — just UI), Rules (list + disable/enable, no param editing), Services (read-only, hardcoded stocker).
- Time-range picker, severity colors, optimistic UI with undo toasts.

**Ops:**
- `docker-compose.yml` with: api, worker (single process for v1), frontend, postgres, redis.
- Volume mounts so the worker can read nginx's access log and write its deny conf.
- A `services.yaml` example configured for stocker.
- Bootstrap script: creates admin user, applies initial migration.

### v1 explicitly does NOT include

- Multi-service support (enforcement worker is hardcoded to one service config).
- TimescaleDB (volume doesn't warrant it yet).
- Alert delivery to Slack/email/etc.
- Rule parameter editing.
- Replay / backfill.
- Geo-IP enrichment.
- Allowlist UI for adding/removing (just a config file).
- Tests beyond smoke tests.

### v1 acceptance criteria

1. Pointing the worker at stocker's nginx access log, the Overview screen shows the same scanner patterns the manual log investigation found (within 60s of starting up).
2. Clicking "Block" on a scanner IP writes the deny conf, reloads nginx, and subsequent requests from that IP return 403 (verifiable by `curl`).
3. Clicking "Unblock" reverses it.
4. Restarting the api/worker doesn't lose state (blocks persist; ingest resumes from where it left off).
5. Lockout prevention: trying to block the configured allowlist IP returns an error and does not apply.

### v1 sequencing (suggested)

1. Repo scaffolding: `backend/` (FastAPI), `frontend/` (CRA or Vite + TS), `docker-compose.yml`. Hello-world endpoints. (0.5 day)
2. DB schema + migrations. (0.5 day)
3. nginx log parser + tailer + Redis stream publish. Verify by reading stream with `redis-cli`. (1 day)
4. Rule engine framework + the three v1 rules. Verify by tailing signals stream. (1 day)
5. Action dispatcher + ip_blocks writes. (0.5 day)
6. Enforcement worker: render template, atomic write, `nginx -t`, reload. (1 day)
7. API: events, signals, blocks, services, auth endpoints. (1 day)
8. Frontend: shell, Overview, Live. Real-time WebSocket. (1.5 days)
9. Frontend: Attackers + IP drawer, Blocks + dialog, Audit. (1 day)
10. Lockout prevention, allowlist config, smoke tests, dogfood against real traffic. (1 day)

~9 days of focused work, padded for integration/debug.

---

## v2 — Multi-service, real alerting, full rule surface (target: ~1 month)

**Goal:** Sentry is now your homelab-wide monitor. Every public service is wired in, you get alerts on your phone, and you can tune rules without editing code.

### v2 scope

- **Multi-service ingest.** Add services via UI; each gets its own tailer (or shared tailer with service routing). Validate per service.
- **Multi-service enforcement.** Per-service enforcement workers; the lifecycle from enforcement.md fully implemented including reconciliation and per-service health.
- **TimescaleDB migration.** Convert `http_events` and `signals` to hypertables; retention job; aggregates table for long-range charts.
- **Alert delivery.** Slack, Discord, email (SMTP), generic webhook. Alert dedup, severity-based routing, quiet hours.
- **Full rule catalog from v2 section of detection-rules.md:**
  - `auth-abuse-4xx-cluster`, `auth-abuse-credential-spray`
  - `correlation-multi-signal` (severity escalation)
  - `geo-anomaly` (MaxMind GeoLite2 enrichment pipeline)
  - `tor-exit-node` (daily list fetch)
- **Rule parameter editing.** UI generated from `rules.params_schema`; "test against history" backfill.
- **Allowlist UI** for IPs/CIDRs with lockout-prevention.
- **API tokens** for programmatic admin (CLI client ships).
- **Audit log filtering + export.**
- **Tests:** unit tests for parsers, rules, enforcement render/reload; integration tests for the block lifecycle; e2e for the unblock-under-load path.

### v2 acceptance criteria

1. Adding a new service via the UI (pointing at its access log + reload command) results in ingest within 60s and enforcement working within 5s of a block.
2. A real Slack alert fires on the next scanner wave and dedups correctly (one alert per `alert_key`).
3. Tuning a rule's threshold via UI takes effect immediately, with no service restart.
4. Enforcement health panel accurately reflects per-service state; a deliberately-broken reload surfaces as degraded within the polling window.

---

## v3 — Real-time WAF, Sentry-as-proxy, threat intel (target: multi-quarter)

**Goal:** Sentry evolves from "monitors and reacts" to "sits in the path and decides in real time." Optional but powerful.

### v3 scope (vision-level; will be detailed when v2 ships)

- **Sentry as the reverse proxy.** Optional mode where Sentry fronts all services, makes in-process block decisions, terminates TLS. See enforcement.md "Future."
- **TLS-layer rules:** `sni-mismatch`, `tls-fingerprint-known-bad` (JA3/JA4).
- **Payload heuristics:** lightweight SQLi/XSS pattern matching on query strings. NOT positioned as a full WAF — a complement to metadata rules.
- **Behavioral baselines:** per-IP/per-service learned normal behavior; flag deviations.
- **Threat-intel feed integration:** commercial feeds (AlienVault OTX free tier, etc.) for IP reputation enrichment.
- **OIDC auth** for federating against the homelab's identity provider.
- **Viewer role** with read-only dashboard access.
- **Mobile-responsive polish** (responsive web; native app still out of scope).
- **Multi-homelab federation** (stretch): one Sentry aggregating from multiple physical sites.

### v3 non-goals (still)

- SaaS / multi-tenant.
- Native mobile app.
- Body-level WAF (we stay metadata-focused).

---

## Cross-cutting work (every phase)

- **Backups:** nightly `pg_dump` of the Sentry DB; documented restore procedure.
- **Observability of Sentry itself:** Sentry's own logs ship to your existing ELK; health endpoint for uptime monitoring.
- **Security hardening of Sentry:** the monitor is a high-value target (compromise it → unblock everything). Internal-only exposure, strong auth, audit every config change.
- **Docs:** each phase ships with updated docs and a migration runbook.

---

## Risks & mitigations

| Risk | Mitigation |
|---|---|
| Enforcement bug locks you out of your own service | Allowlist preflight, quick-unblock UX, manual file-edit recovery procedure (documented), bootstrap CLI. |
| Sentry becomes a target itself | Bind admin UI to internal network only; require VPN/Tailscale to reach; rate-limit auth; alert on repeated 401s against Sentry's own login. |
| False positives block legit users | Conservative auto-block defaults (only on near-zero-FP rules like CVE probes); per-rule hit counters visible in UI so misfires are noticed; one-click unblock with audit trail. |
| Log format drift on a service breaks ingest | Per-service ingest health metrics; degrade gracefully (log loudly, don't crash worker); tests for each parser. |
| Postgres becomes a bottleneck at high volume | v1 won't hit this; v2 introduces TimescaleDB hypertables + retention; v3 can shard by service if needed. |
| Scope creep ("while we're at it, add...") | Phase scope is locked at start; new ideas go to backlog. This is enforced by discipline, not by tooling. |

---

## Decision log (key choices and why)

Recorded here so future-you doesn't re-litigate them. Each links to the doc that justifies the call.

| Decision | Rationale | Doc |
|---|---|---|
| Python/FastAPI stack | Matches homelab, async, fast to ship. | README |
| Postgres + Timescale over Elasticsearch | One fewer cluster; homelab volume fits. | architecture.md |
| Tailed logs as primary source | Path/UA/status are the signal scanners leak; NetFlow isn't. | architecture.md |
| Generate nginx config + reload (v1/v2) | Cross-service without re-architecting service exposure. | enforcement.md |
| Rules in Python, metadata in DB | Rules need state/correlation; DSLs grow into bad languages. | architecture.md |
| No ML anomaly detection in v1/v2 | Thresholds with good defaults > opaque model at homelab scale. | detection-rules.md |
| MVP scoped to single service | Get end-to-end working before generalizing; dogfood against the real traffic that motivated the project. | this doc |
