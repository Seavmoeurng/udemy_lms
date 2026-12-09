#!/bin/sh
set -eu

echo "[catalog-service] Running Alembic migrations..."
alembic upgrade head

echo "[catalog-service] Running initial catalog seed check..."
python seed.py

echo "[catalog-service] Starting Uvicorn on port ${PORT:-8002}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8002}"
