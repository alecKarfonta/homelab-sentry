# Homelab Sentry

Self-hosted security monitor for public-facing homelab services. Ingests nginx access logs, detects scanners and abuse, shows them in a dashboard, and blocks IPs across every protected service from one place.

**Stack:** FastAPI · PostgreSQL · Redis · React · Docker Compose

---

## Quick start

```bash
git clone https://github.com/alecKarfonta/homelab-sentry.git
cd homelab-sentry
./scripts/bootstrap.sh
```

Dashboard: http://localhost:8080 · API: http://localhost:8000

Log in with `SENTRY_ADMIN_EMAIL` / `SENTRY_ADMIN_PASSWORD` from `.env` and change the password immediately.

---

## Wiring it up

Sentry runs on a host that can **read** your nginx access logs and **write** a deny-list directory your proxies include:

```nginx
include /etc/nginx/sentry/*.conf;
```

1. Copy and edit `config/services.example.yaml` → `config/services.yaml` (log paths, reload commands).
2. Copy `docker-compose.override.example.yaml` → `docker-compose.override.yaml` — mount your log dir and `/etc/nginx/sentry`.
3. Mount `/etc/nginx/sentry` (read-only) on each protected nginx and add the `include` line.
4. Set `ALLOWLIST_IPS` in `.env` before enabling auto-block.
5. `docker compose up -d sentry-worker`

Paths in `services.yaml` are inside the worker container — map host paths via volume mounts. For multi-upstream edge proxies, use `route_prefixes` and `is_fallback` (see the example config).

Full install guide: [docs/deployment.md](docs/deployment.md)

---

## Docs

| Doc | Contents |
|---|---|
| [deployment.md](docs/deployment.md) | Volume mounts, config reference, ops, troubleshooting |
| [architecture.md](docs/architecture.md) | Components and data flow |
| [detection-rules.md](docs/detection-rules.md) | What gets flagged |
| [enforcement.md](docs/enforcement.md) | How blocks become nginx denies |
| [roadmap.md](docs/roadmap.md) | Current scope and future work |

---

MIT · [LICENSE](LICENSE)
