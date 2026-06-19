#!/usr/bin/env bash
# Homelab Sentry — first-run bootstrap.
#
# - Creates .env from .env.example if missing.
# - Creates config/services.yaml from the example if missing.
# - Generates random secrets if the example placeholders are still present.
# - Applies DB migrations.
# - Brings up the stack.
#
# Idempotent: re-running it after first setup is safe.
set -euo pipefail

cd "$(dirname "$0")"

bold() { printf '\033[1m%s\033[0m\n' "$*"; }
info() { printf '\033[36m[i]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[!]\033[0m %s\n' "$*"; }
ok()   { printf '\033[32m[✓]\033[0m %s\n' "$*"; }

rand() { openssl rand -hex 32 2>/dev/null || python3 -c "import secrets; print(secrets.token_hex(32))"; }

if [ ! -f .env ]; then
  cp .env.example .env
  info "created .env from .env.example"

  # Generate random secrets if the placeholders are still present.
  if grep -q "replace_with_long_random_string" .env; then
    pg_pw="$(rand)"
    secret="$(rand)"
    sed -i.bak \
      -e "s|POSTGRES_PASSWORD=replace_with_long_random_string|POSTGRES_PASSWORD=${pg_pw}|g" \
      -e "s|postgresql+asyncpg://sentry:replace_with_long_random_string@sentry-postgres|postgresql+asyncpg://sentry:${pg_pw}@sentry-postgres|g" \
      -e "s|SENTRY_SECRET_KEY=replace_with_long_random_string|SENTRY_SECRET_KEY=${secret}|g" \
      .env
    rm -f .env.bak
    ok "generated random postgres password + JWT secret"
  fi
  warn "edit .env to set SENTRY_ADMIN_EMAIL / SENTRY_ADMIN_PASSWORD + ALLOWLIST_IPS"
else
  ok ".env exists"
fi

if [ ! -f config/services.yaml ]; then
  cp config/services.example.yaml config/services.yaml
  ok "created config/services.yaml from example"
  warn "edit config/services.yaml to point at your nginx access log"
else
  ok "config/services.yaml exists"
fi

if [ ! -f docker-compose.override.yaml ]; then
  if [ -f docker-compose.override.example.yaml ]; then
    warn "no docker-compose.override.yaml found — see docker-compose.override.example.yaml for required volume mounts"
  fi
fi

bold "building images…"
docker compose build

bold "starting postgres + redis…"
docker compose up -d sentry-postgres sentry-redis

info "waiting for postgres…"
for _ in $(seq 1 30); do
  if docker compose exec -T sentry-postgres pg_isready -U "${POSTGRES_USER:-sentry}" >/dev/null 2>&1; then
    ok "postgres is up"
    break
  fi
  sleep 1
done

bold "applying migrations…"
docker compose run --rm sentry-api sentry-cli migrate

bold "bringing up the full stack…"
docker compose up -d

ok "done. UI: http://localhost:8080  API: http://localhost:8000"
warn "log in with the SENTRY_ADMIN_EMAIL / SENTRY_ADMIN_PASSWORD from .env and change the password immediately."
