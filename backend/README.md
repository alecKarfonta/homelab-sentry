# Homelab Sentry backend

FastAPI app, ingest workers, rule engine, and enforcement workers. See
`docs/roadmap.md` for the v1 scope and `docs/architecture.md` for component
responsibilities.

## Layout

```
backend/
├── pyproject.toml
└── src/backend/
    ├── app.py            # FastAPI app factory + uvicorn entrypoint
    ├── config.py         # settings (env-driven) + services.yaml loader
    ├── db.py             # async SQLAlchemy engine + session
    ├── logging.py        # structlog setup
    ├── models/           # ORM models
    ├── schemas/          # Pydantic request/response schemas
    ├── api/              # routers (auth, events, signals, blocks, ...)
    ├── auth/             # bcrypt + JWT
    ├── ingest/           # nginx log parsers + position-aware tailer
    ├── rules/            # rule engine + v1 rules
    ├── enforcement/      # nginx deny-conf worker
    ├── worker.py         # ingest + rules + dispatcher + enforcement loop
    ├── cli.py            # block/unblock/retention/bootstrap commands
    ├── bootstrap.py      # first-run admin + rules seed
    └── migrations/       # alembic
```

## Run locally (without Docker)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export $(cat ../.env | xargs)
sentry-api     # uvicorn on :8000
sentry-worker  # all background loops in one process
```

See `docs/deployment.md` for the docker-compose setup.
