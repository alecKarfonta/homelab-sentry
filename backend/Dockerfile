# Backend image — runs both the API and the worker.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install deps first for layer cache.
COPY backend/pyproject.toml ./backend/pyproject.toml
COPY backend/README.md ./backend/README.md
COPY backend/src/backend/__init__.py ./backend/src/backend/__init__.py
RUN pip install --upgrade pip && pip install -e ./backend

# Now copy the rest of the backend.
COPY backend/ ./backend/

ENV PYTHONPATH=/app/backend/src
WORKDIR /app/backend

# Default to API; worker overrides the command.
EXPOSE 8000
CMD ["sentry-api"]
