# Homelab Sentry

A self-hosted security monitor and traffic-control plane for environments that expose services to the internet. Homelab Sentry ingests reverse-proxy access logs, detects scanners and abuse patterns, surfaces them in a dashboard, and lets you block IPs across every protected service from one place.

**Status:** v1 is implemented and runnable via Docker Compose. See [docs/roadmap.md](docs/roadmap.md) for what comes next.

---

## The problem

If you run public-facing services behind nginx (or similar), a large share of traffic is often noise: CVE probes, credential stuffing, bot scans, and vulnerability crawlers. That traffic frequently never reaches your application — the reverse proxy answers with a static page or generic 404 — so per-app monitoring and rate limits miss it entirely.

At the same time, abuse signal is scattered: each service has its own log file, each app has its own rules, and blocking one IP means editing multiple configs. Homelab Sentry centralizes ingestion, detection, visibility, and enforcement.

---

## What it does

| Capability | Description |
|---|---|
| **Ingest** | Tails nginx access logs in real time (combined or JSON format). Position-aware — survives restarts without re-reading the whole file. |
| **Detect** | Composable rules: CVE/exploit probe paths, known scanner user-agents, per-IP rate bursts. Thresholds and auto-block behavior are configurable per rule in the UI. |
| **Visualize** | Overview, live event stream, attacker leaderboard, analytics charts (severity over time, heatmaps, service traffic, alert trends). |
| **Enforce** | Writes nginx `deny` lists and reloads the proxy. One block applies everywhere you configure. |
| **Alert** | In-app alerts with WebSocket toasts. External delivery (Slack, email, webhooks) is planned. |
| **Scan** | Periodic and on-demand vulnerability scans (HTTP probes, port checks, TLS inspection) against configured targets. |

---

## How deployment works

Homelab Sentry runs as a small Docker Compose stack on a host that can **read** your protected services' access logs and **write** a shared deny-list directory those services include.

```
  internet
      │
      ▼
┌─────────────────────────────────────────────────────────┐
│  reverse proxy (nginx) per service                      │
│    access.log ──read──▶  sentry-worker                  │
│    include deny.conf ◀──write──  enforcement loop       │
└─────────────────────────────────────────────────────────┘
      ▲
      │  admin browser (VPN / internal network recommended)
      │
  sentry-frontend (:8080)  ◀──▶  sentry-api (:8000)
                                      │
                               postgres + redis
```

**Components:** `sentry-api` (REST + WebSocket), `sentry-worker` (ingest, rules, enforcement, scans), `sentry-frontend` (React dashboard), `sentry-postgres`, `sentry-redis`.

Each protected service needs one extra line in its nginx `server` block:

```nginx
include /etc/nginx/sentry/*.conf;
```

Sentry generates per-service deny files in that directory. See [integrations/nginx-include.example.conf](integrations/nginx-include.example.conf) and [docs/deployment.md](docs/deployment.md) for the full walkthrough.

---

## Quick start

**Prerequisites:** Docker 24+ and Docker Compose v2. nginx 1.18+ on services you want to protect.

```bash
git clone https://github.com/alecKarfonta/homelab-sentry.git
cd homelab-sentry
./scripts/bootstrap.sh
```

The bootstrap script creates `.env` and `config/services.yaml` from the examples, generates random secrets, runs migrations, and starts the stack.

| Service | URL |
|---|---|
| Dashboard | http://localhost:8080 |
| API | http://localhost:8000 |

Log in with `SENTRY_ADMIN_EMAIL` / `SENTRY_ADMIN_PASSWORD` from `.env`, then change the password immediately.

### Connect your logs

1. **Edit `config/services.yaml`** — define each service you want to monitor (log path, enforcement path, reload command). Start from [config/services.example.yaml](config/services.example.yaml).

2. **Mount host paths into the worker** — copy [docker-compose.override.example.yaml](docker-compose.override.example.yaml) to `docker-compose.override.yaml` and point at your nginx log directory and deny-conf directory:

   ```yaml
   services:
     sentry-worker:
       volumes:
         - /var/log/nginx:/var/log/nginx:ro
         - /etc/nginx/sentry:/etc/nginx/sentry
   ```

3. **Mount the deny directory on each protected service** (read-only) and add the `include` line above.

4. **Set `ALLOWLIST_IPS` in `.env`** to your home network or VPN egress so you cannot lock yourself out.

5. **Restart the worker:** `docker compose up -d sentry-worker`

Paths in `services.yaml` are as seen **inside the worker container**, not on the host. Use volume mounts to map host paths to those locations.

### Verify it is working

```bash
# From a non-allowlisted IP, hit a known probe path on a protected service
curl -I https://your-service.example/.env

# Within ~60s the dashboard should show the event and a detection signal.
# If auto-block is enabled on the matching rule, subsequent requests return 403.
```

---

## Configuration

### Single service

One app, one log file, one deny conf — the simplest setup. See the `stocker` example in [config/services.example.yaml](config/services.example.yaml).

### Multiple services, separate logs

Add one entry per service. Each has its own `log_source.path` and `enforcement.deny_conf_path`.

### Edge proxy with a shared access log

When one nginx front door serves many upstreams from a single `access.log`, group services by log path and attribute traffic with `route_prefixes`:

```yaml
services:
  - name: edge
    log_source:
      path: /var/log/nginx/access.log
    is_fallback: true          # unmatched paths (probes, unknown routes)

  - name: api
    log_source:
      path: /var/log/nginx/access.log
      route_prefixes: ["/api"]
    enforcement:
      type: nginx_deny_conf
      deny_conf_path: /etc/nginx/sentry/api.conf
      reload_cmd: ["nginx", "-s", "reload"]
```

Longest-prefix wins. The fallback service catches scanner traffic that does not match any upstream.

### Vulnerability scans

Add `scan_targets` to a service definition (or trigger manual scans from the UI):

```yaml
scan_targets:
  - https://your-service.example
  - http://10.0.0.5:8080
```

Scans run on a schedule (`SCAN_INTERVAL_SECONDS` in `.env`, default 6 hours) or on demand from the **Scans** page.

### Environment variables

See [.env.example](.env.example). The important ones:

| Variable | Purpose |
|---|---|
| `SENTRY_ADMIN_EMAIL` / `SENTRY_ADMIN_PASSWORD` | Bootstrap admin (first run only) |
| `ALLOWLIST_IPS` | CIDRs that bypass rules and cannot be blocked |
| `EVENT_RETENTION_DAYS` | How long raw events are kept |
| `BLOCK_DEFAULT_TTL_HOURS` | Default block duration when a rule does not specify one |
| `SCAN_INTERVAL_SECONDS` | Periodic scan interval |

Full reference: [docs/deployment.md](docs/deployment.md).

---

## Dashboard

| Page | Purpose |
|---|---|
| **Overview** | At-a-glance stats and recent activity |
| **Live** | Real-time event stream |
| **Attackers** | Top external IPs; allowlisted/internal IPs shown separately |
| **Blocks** | Active, pending, and expired blocks |
| **Alerts** | Triggered alert history |
| **Rules** | Enable/disable rules; edit thresholds and auto-block behavior |
| **Scans** | Vulnerability scan runs and findings |
| **Analytics** | Charts: severity over time, attack heatmap, service traffic, alert trends |
| **Services** | Monitored service health and enforcement status |
| **Audit** | Immutable action log |
| **Settings** | Password change |

---

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI |
| Storage | PostgreSQL |
| Cache / queues | Redis |
| Frontend | React 18, TypeScript, MUI, Recharts |
| Enforcement | nginx deny-list generation + reload |
| Deployment | Docker Compose |

---

## Repo layout

```
homelab-sentry/
├── docker-compose.yml              # full stack
├── docker-compose.override.example.yaml
├── .env.example
├── config/services.example.yaml
├── scripts/bootstrap.sh
├── docs/                           # architecture, deployment, rules, roadmap
├── backend/                        # FastAPI, ingest, rules, enforcement, scanner
├── frontend/                       # React dashboard
└── integrations/                   # nginx include snippet
```

---

## Documentation

Read in this order:

1. [docs/architecture.md](docs/architecture.md) — component responsibilities
2. [docs/deployment.md](docs/deployment.md) — install, volume mounts, operations
3. [docs/detection-rules.md](docs/detection-rules.md) — what gets flagged
4. [docs/enforcement.md](docs/enforcement.md) — how blocks become nginx denies
5. [docs/roadmap.md](docs/roadmap.md) — current scope and future phases

---

## Security notes

- **Do not expose the admin UI to the internet.** Use a VPN, Tailscale, or an internal-only bind.
- **Set `ALLOWLIST_IPS`** before enabling auto-block rules.
- **Change the bootstrap password** immediately after first login.
- **Scope `reload_cmd` carefully** — the worker runs it with the container's privileges.

---

## License

MIT. See [LICENSE](LICENSE).
