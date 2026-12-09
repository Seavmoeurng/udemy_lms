#!/bin/sh
set -eu

echo "[identity-service] Running Alembic migrations..."
alembic upgrade head

echo "[identity-service] Running initial user seed check..."
python seed.py

echo "[identity-service] Starting Uvicorn on port ${PORT:-8001}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8001}"
