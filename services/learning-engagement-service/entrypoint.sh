#!/bin/sh
set -eu

echo "[learning-engagement-service] Running Alembic migrations..."
alembic upgrade head

echo "[learning-engagement-service] Running initial quiz seed check..."
python seed.py

echo "[learning-engagement-service] Starting Uvicorn on port ${PORT:-8004}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8004}"
