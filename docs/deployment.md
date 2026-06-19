# Deployment

How to run Homelab Sentry. This doc describes the v1 deployment — Docker Compose on a single host, with the worker able to read nginx access logs and write the generated deny-list on every service you want to protect.

Later phases (k3s, Sentry-as-proxy, multi-host federation) are out of scope here and will get their own docs when they ship.

---

## Prerequisites

- Docker 24+ and Docker Compose v2.
- One Linux host in your homelab that:
  - Can reach (or run) the nginx instances for the services you want to protect.
  - Has persistent storage for Postgres data.
  - Is reachable by you (the admin) over the network, ideally via Tailscale/WireGuard rather than open internet.
- nginx 1.18+ on each protected service (in a container or on the host).
- Existing services (stocker, grafana, etc.) up and running — Sentry is *alongside*, not replacing.

---

## Architecture of the deployment

```
                  ┌──────────────── homelab host ─────────────────┐
                  │                                               │
   internet ─────▶│  :443  nginx (stocker)                        │
                  │        │ access.log ───────┐                  │
                  │        │ generated deny ─◀─┼────┐             │
                  │        │                   │    │             │
                  │  :443  nginx (grafana)     │    │             │
                  │        │ access.log ───────┤    │             │
                  │        │ generated deny ─◀─┤    │             │
                  │        │                   │    │             │
                  │  ┌─────────────────────────┴──┐ │             │
                  │  │  sentry-api (FastAPI)      │ │             │
                  │  │  sentry-worker (ingest +   │─┘  writes     │
                  │  │    rules + enforcement)    │    deny.conf  │
                  │  │  sentry-frontend (nginx +  │               │
                  │  │    React build)            │               │
                  │  │  sentry-postgres           │               │
                  │  │  sentry-redis              │               │
                  │  └────────────────────────────┘               │
                  │           ▲                                   │
                  │  internal ┃ admin browser (you)               │
                  └───────────┼───────────────────────────────────┘
                              │ (Tailscale / VPN recommended)
                              ▼
                          your laptop
```

The crucial bits:

- Sentry's `worker` container has **two volume mounts** that cross the container boundary:
  1. **Read:** every protected service's nginx access log.
  2. **Write:** a directory that every protected service's nginx includes from.
- Each protected service's `nginx.conf` gets one extra `include` line. That's the only change to existing services.

---

## Step-by-step v1 install

### 1. Clone and configure

```bash
git clone <your-repo-url> ~/homelab-sentry
cd ~/homelab-sentry
cp config/services.example.yaml config/services.yaml
cp .env.example .env
```

Edit `.env`:

```dotenv
# Postgres
POSTGRES_USER=sentry
POSTGRES_PASSWORD=generate_a_long_random_string_here
POSTGRES_DB=sentry
DATABASE_URL=postgresql+asyncpg://sentry:${POSTGRES_PASSWORD}@sentry-postgres:5432/sentry

# Redis
REDIS_URL=redis://sentry-redis:6379/0

# Auth
SENTRY_SECRET_KEY=another_long_random_string
JWT_ALGORITHM=HS256
JWT_EXPIRES_MINUTES=10080   # 7 days

# Bootstrap admin (created on first run)
SENTRY_ADMIN_EMAIL=you@example.com
SENTRY_ADMIN_PASSWORD=change_me_immediately

# Lockout prevention — your home IP / VPN range
ALLOWLIST_IPS=192.0.2.0/24,198.51.100.42
```

Edit `config/services.yaml` — point at stocker for v1:

```yaml
services:
  - name: stocker
    description: Stock prediction app
    color: "#2962FF"
    log_source:
      type: nginx_file
      path: /var/log/nginx/stocker.access.log
    enforcement:
      type: nginx_deny_conf
      deny_conf_path: /etc/nginx/sentry/stocker.conf
      reload_cmd: ["docker", "exec", "stock-frontend", "nginx", "-s", "reload"]
    is_active: true
```

(The paths above are as seen *inside* the sentry-worker container — see volume mounts below.)

### 2. Volume mounts

Sentry's worker needs to read your service's log and write its deny conf. The cleanest way is to share the relevant host directories with the worker container.

For stocker running in the `stock-frontend` container with logs on the host at `/var/log/nginx/stocker.access.log`:

```yaml
# docker-compose.override.yaml (host-specific, gitignored)
services:
  sentry-worker:
    volumes:
      # Read service access logs
      - /var/log/nginx:/var/log/nginx:ro
      # Write generated deny confs (also mounted read-only on each service's nginx)
      - /etc/nginx/sentry:/etc/nginx/sentry
```

And on the protected service's container (`stock-frontend`):

```yaml
# In stocker's docker-compose, add to stock-frontend:
services:
  stock-frontend:
    volumes:
      - /etc/nginx/sentry:/etc/nginx/sentry:ro
```

### 3. nginx `include` on the protected service

Edit stocker's nginx config (`/etc/nginx/conf.d/stocker.conf` or equivalent):

```nginx
server {
    listen 443 ssl http2;
    server_name stockastic.us;

    # ... existing location/server config ...

    # Homelab Sentry deny list
    include /etc/nginx/sentry/*.conf;
}
```

Test and reload once manually:

```bash
docker exec stock-frontend nginx -t
docker exec stock-frontend nginx -s reload
```

(The file `/etc/nginx/sentry/stocker.conf` will not exist yet — that's fine; nginx tolerates an empty `include` glob. Sentry creates it on first enforcement run.)

### 4. Bring up Sentry

```bash
docker compose up -d
docker compose logs -f sentry-api    # watch for "Application startup complete"
```

First-run tasks that happen automatically:
- DB migrations applied.
- Bootstrap admin user created from `SENTRY_ADMIN_EMAIL` / `SENTRY_ADMIN_PASSWORD`.
- Default rules loaded into the `rules` table.
- Ingest worker starts tailing; rule engine starts consuming; enforcement worker starts polling.

### 5. Verify

```bash
# Hit stocker from a non-allowlisted IP (or use a VPN/proxy)
curl -I https://stockastic.us/.env

# Within ~60s, the Sentry UI at http://<sentry-host>:8080 should show:
#  - an event for the /.env request
#  - a high-severity signal from cve-probe-path
#  - a block created and applied
# Subsequent curl from the same IP returns 403
```

Login to the UI with the bootstrap admin credentials; change the password immediately.

---

## Configuration reference

### `config/services.yaml`

Describes each monitored service. Loaded at startup; live-edited via UI in v2.

```yaml
services:
  - name: stocker                # required, unique, slug-safe
    description: Stock app       # optional
    color: "#2962FF"             # UI accent
    log_source:
      type: nginx_file           # v1: only nginx_file
      path: /var/log/nginx/stocker.access.log
      format: combined           # 'combined' (default) | 'json'
    enforcement:
      type: nginx_deny_conf      # v1: only nginx_deny_conf
      deny_conf_path: /etc/nginx/sentry/stocker.conf
      reload_cmd: ["docker", "exec", "stock-frontend", "nginx", "-s", "reload"]
      reload_timeout_seconds: 10
    is_active: true
    allow_paths: ["/healthz"]    # never flagged on this service
```

### `.env`

See `.env.example` for the full list. Critical ones:

| Var | Required | Default | Notes |
|---|---|---|---|
| `DATABASE_URL` | yes | — | asyncpg URL |
| `REDIS_URL` | yes | — | |
| `SENTRY_SECRET_KEY` | yes | — | JWT signing |
| `SENTRY_ADMIN_EMAIL` | yes (first run) | — | bootstrap admin |
| `SENTRY_ADMIN_PASSWORD` | yes (first run) | — | change immediately |
| `ALLOWLIST_IPS` | recommended | — | comma-separated CIDRs |
| `LOG_LEVEL` | no | `INFO` | |
| `EVENT_RETENTION_DAYS` | no | `30` | raw event retention |
| `ENFORCEMENT_POLL_SECONDS` | no | `1` | how often enforcement worker checks for pending blocks |
| `BLOCK_DEFAULT_TTL_HOURS` | no | `24` | when not specified per-rule |

---

## Operating Sentry

### Backups

Postgres holds everything valuable. Nightly:

```bash
docker exec sentry-postgres pg_dump -U sentry sentry | gzip > backups/sentry-$(date +%F).sql.gz
```

Retain as per your normal backup policy. Restore:

```bash
gunzip -c backups/sentry-DATE.sql.gz | docker exec -i sentry-postgres psql -U sentry sentry
```

### Upgrades

```bash
git pull
docker compose build
docker compose run --rm sentry-api python -m backend.migrate   # applies any new migrations
docker compose up -d
```

Migrations are forward-only and idempotent. Down-migrations exist for the previous version only (rollback safety net).

### Logs

Sentry's own logs (who'd monitor the monitor's logs?) ship to stdout, captured by Docker. Recommend forwarding to your existing ELK:

```yaml
# docker-compose.override.yaml
services:
  sentry-api:
    logging:
      driver: fluentd
      options:
        fluentd-address: localhost:24224
        tag: sentry.api
```

### Health checks

- `GET /healthz` → 200 if api is up, DB reachable, Redis reachable.
- `GET /healthz/ready` → 200 only when ingest worker is alive (heartbeat in Redis within last 10s) and enforcement lag is below threshold.

Wire these into your existing uptime monitor (Uptime Kuma, etc.). Sentry monitoring itself going down is critical.

---

## Security hardening (do this before exposing)

1. **Don't expose the admin UI to the internet.** Bind to Tailscale/WireGuard. The monitor is a high-value target.
2. **Rotate the bootstrap admin password** immediately after first login.
3. **Enable API token auth** for any programmatic access; never embed the admin password in scripts.
4. **Restrict `reload_cmd` blast radius.** The worker runs `reload_cmd` with whatever privileges the container has. Don't grant it more than `nginx -s reload`. If you must use `docker exec`, scope the Docker socket access to just the `nginx -s reload` command via a small wrapper, not full socket mount.
5. **Backups are sensitive** — they contain IP addresses of attackers and your own users. Encrypt at rest.
6. **Audit log is immutable from the app.** If you want true immutability, ship audit logs to a write-once destination (S3 with object lock, or a separate append-only store).

---

## Common operations

| Task | How |
|---|---|
| Add a new service (v1) | Edit `config/services.yaml`, restart `sentry-worker`, mount the new log + deny dir, add `include` to that service's nginx. |
| Block an IP immediately | UI → Attackers → row menu → Block everywhere. Or: `docker exec sentry-api python -m backend.cli block 203.0.113.5 --services all --reason "manual"` |
| Unblock | UI → Blocks → Unblock. Or CLI equivalent. |
| Disable a rule | UI → Rules → toggle. |
| See why an IP was blocked | UI → Attackers → row → IP detail drawer → Signals. |
| Recover from a wedged enforcement | UI → Services → row → "Retry reload". If Sentry itself is unreachable: edit the deny file directly on disk, `nginx -s reload` by hand, fix Sentry, let reconciliation converge. |
| Force-expire all auto-blocks from a rule (e.g. after a rule misfire) | UI → Rules → row → "Expire all blocks from this rule" (audit-logged). |

---

## Troubleshooting

### "No events showing up"

- Check `sentry-worker` logs for ingest errors.
- Confirm the log path inside the container matches `services.yaml` (`docker compose exec sentry-worker ls -la /var/log/nginx/`).
- Confirm the log file is being written to (tail it on the host).
- Check the parser format matches (`combined` vs `json`).

### "Block created but not applied"

- UI → Blocks → "Pending enforcement" section will show the row with `last_error`.
- UI → Services → check the service's enforcement health.
- Most common: `reload_cmd` fails. Run it by hand to see why.
- File-permission issue: confirm the worker can write `deny_conf_path` (`docker compose exec sentry-worker touch /etc/nginx/sentry/test`).

### "I blocked my own IP and can't reach the UI"

Two recovery paths, in order:

1. **CLI from the Sentry host:**
   ```bash
   docker exec sentry-api python -m backend.cli unblock YOUR.IP.ADDR.ESS
   ```
2. **Manual file edit** (if Sentry itself is unreachable):
   ```bash
   # On the host, edit the deny file directly
   sudo nano /etc/nginx/sentry/stocker.conf   # remove your IP line
   docker exec stock-frontend nginx -s reload
   ```
   When Sentry recovers, reconciliation will note the drift in audit log; that's expected and harmless.

### "Postgres disk filling up"

Raw events are the bulk. Reduce `EVENT_RETENTION_DAYS`, restart worker, the retention job will clean up next run. For immediate relief: `docker exec sentry-api python -m backend.cli retention enforce`.

---

## What v1 deployment does NOT include

- TLS termination for the Sentry UI itself (use a reverse proxy or Tailscale HTTPS for v1).
- Horizontal scaling (single api + single worker).
- Multi-host enforcement (worker must run on a host that can reach each service's nginx).
- Automated backups (cron job is your responsibility in v1).
- Sentry-as-proxy mode (v3).
