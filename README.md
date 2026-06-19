# Homelab Sentry

A self-hosted security monitor and traffic-control plane for homelabs hosting public services. It ingests logs from every service you expose, detects scanners / probes / abuse, shows you what's happening in a beautiful dashboard, and lets you block IPs across all your services from one place.

> **Status:** v1 implementation in progress. See [docs/roadmap.md](docs/roadmap.md) for the phased plan. The v1 stack (FastAPI backend, React dashboard, nginx enforcement worker, Docker Compose) is scaffolded end-to-end against the design docs.

---

## Why this exists

The motivating investigation: a stock-prediction homelab service (nginx → FastAPI) saw ~8,350 requests in 24h. Three distinct populations showed up:

1. **One legitimate power user** polling stock prices — ~59% of traffic.
2. **Background scanner noise (~10–12%)** — a LeakIX distributed scan from 9 DigitalOcean IPs at 01:35 UTC probing `/.env`, `/.git/config`, `/console/`, `/actuator/env`, `/v2/_catalog`; a WordPress attacker hitting `/wp-admin/install.php` 118×; Palo Alto Cortex Xpanse census traffic.
3. **Real API errors** — minimal, but a dead internal LLM host was being retried 13×.

The interesting part: **none of the scanner traffic was visible in the existing admin panel.** It's served at the nginx layer (returning the SPA shell with 200 for any unknown path) and never reaches FastAPI, so the per-anon-ID abuse system built into that app is blind to it.

That gap is general. Any homelab running multiple public services has the same problem: abuse signal is scattered across per-service logs, detection rules don't compose, and blocking one IP means editing N nginx configs. **Homelab Sentry exists to centralize that.**

---

## What it does (target state)

- **Ingest** access logs (nginx, Caddy, Traefik, app logs) from every public service, tailing them in real time.
- **Detect** malicious activity via composable rules: known scanner user-agents, CVE/exploit probe paths, 4xx burst patterns, geographic anomalies, credential-stuffing velocity.
- **Visualize** everything: live traffic map, top attackers, attack-type breakdowns, per-service timelines, threat intel enrichments.
- **Enforce** IP blocks across all services from one UI — generates nginx `deny` lists and reloads, or drives a programmatic reverse proxy.
- **Alert** you when it matters: Slack / Discord / email / webhook on critical events (e.g. new CVE scanner wave, a successful auth from a Tor exit node, repeated 401s from one IP).

---

## Tech stack (decided)

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3.12 / FastAPI | Matches the rest of the homelab (stocker); async, great for both HTTP and the long-running log-tail workers. |
| Storage | PostgreSQL + TimescaleDB (optional) | Postgres for relational state (blocks, rules, services); TimescaleDB hypertables for time-series event storage at scale. |
| Cache / queues | Redis | Rule-evaluation scratch space, alert dedup, Celery task queue. |
| Frontend | React 18 + TypeScript + MUI | Dark-theme dashboard matching the homelab aesthetic; charting via Recharts/ECharts. |
| Reverse-proxy integration | nginx (primary), Caddy/Traefik (later) | Generates deny-lists and reloads; later versions can BE the proxy. |
| Deployment | Docker Compose | Homelab-native; one `docker-compose up`. |

---

## Repo layout

```
homelab-sentry/
├── README.md                  # you are here
├── LICENSE                    # MIT
├── docker-compose.yml         # full stack: api, worker, frontend, postgres, redis
├── .env.example
├── .gitignore
├── docs/                      # design docs (read these first)
│   ├── architecture.md
│   ├── data-model.md
│   ├── detection-rules.md
│   ├── enforcement.md
│   ├── ui-design.md
│   ├── deployment.md
│   └── roadmap.md
├── backend/                   # FastAPI app + ingest/rules/enforcement workers
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── migrations/            # alembic
│   └── src/backend/
│       ├── app.py             # FastAPI factory + uvicorn entrypoint
│       ├── worker.py          # unified background loop entrypoint
│       ├── cli.py             # block/unblock/retention/migrate commands
│       ├── config.py          # env-driven settings + services.yaml loader
│       ├── db.py redis_client.py logging.py bootstrap.py
│       ├── models/            # ORM (mirrors data-model.md)
│       ├── schemas/           # Pydantic API schemas
│       ├── api/               # routers (auth/events/signals/blocks/...)
│       ├── auth/              # bcrypt + JWT
│       ├── ingest/            # nginx parsers + position-aware tailer
│       ├── rules/             # rule engine + 3 v1 rules
│       ├── loops/             # rule-engine / dispatcher / enforcement / retention
│       ├── actions/ ws/       # action dispatch helpers + WebSocket hub
├── frontend/                  # React 18 + TS + MUI dashboard
│   ├── package.json vite.config.ts tsconfig.json
│   ├── Dockerfile nginx.conf
│   └── src/
│       ├── theme.ts           # git/system dark palette
│       ├── App.tsx main.tsx
│       ├── shell/             # AppShell, TimeRange
│       ├── pages/             # Overview, Live, Attackers, Blocks, Alerts,
│       │                      # Rules, Services, Audit, Settings, Login
│       ├── components/        # SeverityChip, StatCard, PageHeader
│       └── api.ts types.ts useFeed.ts format.ts auth.tsx
├── config/
│   ├── services.example.yaml
│   └── (services.yaml — gitignored)
├── integrations/
│   └── nginx-include.example.conf
└── scripts/
    └── bootstrap.sh
```

---

## Reading order

If you're new to the project, read in this order:

1. **This README** — the why
2. [docs/architecture.md](docs/architecture.md) — the shape and component responsibilities
3. [docs/detection-rules.md](docs/detection-rules.md) — what we actually flag and why
4. [docs/enforcement.md](docs/enforcement.md) — how a click in the UI becomes a real block
5. [docs/data-model.md](docs/data-model.md) — the schemas
6. [docs/ui-design.md](docs/ui-design.md) — what you'll see and click
7. [docs/roadmap.md](docs/roadmap.md) — when each piece lands
8. [docs/deployment.md](docs/deployment.md) — how to run it

---

## Quick start (v1)

```bash
git clone <repo> ~/homelab-sentry && cd ~/homelab-sentry
./scripts/bootstrap.sh           # generates .env, applies migrations, brings up stack
# → UI: http://localhost:8080  API: http://localhost:8000
```

Log in with the bootstrap admin creds from `.env`, change the password immediately,
then edit `config/services.yaml` to point the worker at your nginx access log
(see [docs/deployment.md](docs/deployment.md) for volume mounts).

---

## License

MIT. See [LICENSE](LICENSE).
